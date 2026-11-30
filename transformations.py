import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


CATEGORY_COLUMNS = ("categorie_id", "libelle", "updated_at")
CLIENT_COLUMNS = (
    "client_id", "nom", "prenom", "email", "telephone", "adresse", "ville",
    "code_postal", "date_naissance", "updated_at",
)
PRODUCT_COLUMNS = ("produit_id", "libelle", "categorie_id", "prix", "updated_at")
SALE_COLUMNS = ("vente_id", "date_vente", "client_id", "produit_id", "quantite", "montant")


def parse_integer(value, column):
    try:
        number = int(value)
    except ValueError as error:
        raise ValueError(f"{column} doit être un entier") from error
    if not -(2**31) <= number < 2**31:
        raise ValueError(f"{column} hors plage du type integer")
    return number


def clean_text(value, column, *, required=False):
    cleaned = " ".join(value.split())
    if "\x00" in cleaned:
        raise ValueError(f"Caractère nul dans {column}")
    if required and not cleaned:
        raise ValueError(f"{column} vide")
    return cleaned or None


def parse_updated_at(value):
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError as error:
        raise ValueError("Format de updated_at invalide") from error


def parse_category(row):
    category_id, label, updated_at = row
    return (
        parse_integer(category_id, "categorie_id"),
        clean_text(label, "libelle", required=True),
        parse_updated_at(updated_at),
    )


def parse_client(row):
    client_id, name, first_name, email, phone, address, city, postcode, birth, updated_at = row
    email = email.strip().lower()
    if not re.fullmatch(r"[^@\s\x00]+@[^@.\s\x00]+(?:\.[^@.\s\x00]+)+", email):
        raise ValueError("Format de email invalide")

    postcode = postcode.strip()
    if not re.fullmatch(r"[0-9]{5}", postcode):
        raise ValueError("code_postal doit contenir cinq chiffres")

    try:
        birth_date = date.fromisoformat(birth.strip()) if birth.strip() else None
    except ValueError as error:
        raise ValueError("Format de date_naissance invalide") from error

    first_name = clean_text(first_name, "prenom", required=True)
    return (
        parse_integer(client_id, "client_id"),
        clean_text(name, "nom", required=True).upper(),
        first_name[0].upper() + first_name[1:].lower(),
        email,
        clean_text(phone, "telephone"),
        clean_text(address, "adresse"),
        clean_text(city, "ville"),
        postcode,
        birth_date,
        parse_updated_at(updated_at),
    )


def newest_clients(clients):
    by_id = {}
    for client in clients:
        previous = by_id.get(client[0])
        if previous is None or client[-1] > previous[-1]:
            by_id[client[0]] = client
    return list(by_id.values())


def parse_product(row, category_ids):
    product_id, label, category_id, price, updated_at = row
    category_id = parse_integer(category_id, "categorie_id")
    if category_id not in category_ids:
        raise ValueError(f"Catégorie inconnue : {category_id}")

    try:
        price = Decimal(price.strip())
    except InvalidOperation as error:
        raise ValueError("Format de prix invalide") from error
    if not price.is_finite() or not 0 < price < 10**10:
        raise ValueError("prix doit être strictement positif et tenir dans numeric(12, 2)")
    cents = price.quantize(Decimal("0.01"))
    if cents != price:
        raise ValueError("prix doit avoir au plus deux décimales")

    return (
        parse_integer(product_id, "produit_id"),
        clean_text(label, "libelle", required=True),
        category_id,
        cents,
        parse_updated_at(updated_at),
    )


def parse_sale(row, client_ids, prices):
    sale_id, sold_on, client_id, product_id, quantity, amount = row
    client_id = parse_integer(client_id, "client_id")
    product_id = parse_integer(product_id, "produit_id")
    if client_id not in client_ids:
        raise ValueError(f"Client inconnu : {client_id}")
    if product_id not in prices:
        raise ValueError(f"Produit inconnu : {product_id}")
    try:
        sold_on = date.fromisoformat(sold_on.strip())
    except ValueError as error:
        raise ValueError("Format de date_vente invalide") from error
    if sold_on > date.today():
        raise ValueError("date_vente est dans le futur")
    quantity = parse_integer(quantity, "quantite")
    if quantity <= 0:
        raise ValueError("quantite doit être strictement positive")
    try:
        amount = Decimal(amount.strip())
    except InvalidOperation as error:
        raise ValueError("Format de montant invalide") from error
    if not amount.is_finite() or not 0 <= amount < 10**10:
        raise ValueError("montant doit tenir dans numeric(12, 2) et être positif ou nul")
    cents = amount.quantize(Decimal("0.01"))
    if cents != amount:
        raise ValueError("montant doit avoir au plus deux décimales")
    if abs(cents - quantity * prices[product_id]) > Decimal("0.01"):
        raise ValueError("montant incohérent avec quantite × prix")
    return parse_integer(sale_id, "vente_id"), sold_on, client_id, product_id, quantity, cents
