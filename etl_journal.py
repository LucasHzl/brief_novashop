import csv
import fcntl
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
FIELDS = (
    "date_traitement", "pipeline", "etape", "fichier_entree", "cible",
    "heure_debut", "heure_fin", "duree_s", "lignes_traitees", "lignes_rejetees",
    "statut", "message",
)


@dataclass
class Entree:
    source: str
    cible: str
    debut: datetime
    traitees: int = 0
    rejetees: int = 0
    fin: datetime | None = None
    statut: str = "ok"
    message: str = ""


class JournalETL:
    def __init__(self, etape):
        self.etape = etape
        self.entrees = {}

    def __enter__(self):
        self.debut = datetime.now(timezone.utc)
        return self

    def commencer(self, source, cible):
        entree = Entree(source, cible, datetime.now(timezone.utc))
        self.entrees[cible] = entree
        return entree

    def __exit__(self, exc_type, exc, traceback):
        fin = datetime.now(timezone.utc)
        if exc_type is not None and not self.entrees:
            self.entrees[""] = Entree("", "", self.debut)
        if not self.entrees:
            return

        chemin = Path(os.environ.get("ETL_LOG_PATH", ROOT / "logs" / "etl_log.csv"))
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with chemin.open("a", encoding="utf-8", newline="") as journal:
            fcntl.flock(journal, fcntl.LOCK_EX)
            journal.seek(0, os.SEEK_END)
            writer = csv.writer(journal)
            if journal.tell() == 0:
                writer.writerow(FIELDS)
            for entree in self.entrees.values():
                heure_fin = fin if exc_type else entree.fin or fin
                statut = "error" if exc_type else entree.statut
                message = (
                    f"Chargement interrompu ({exc_type.__name__})"
                    if exc_type else entree.message
                )
                writer.writerow((
                    self.debut.isoformat(), "novashop", self.etape, entree.source, entree.cible,
                    entree.debut.isoformat(), heure_fin.isoformat(),
                    f"{(heure_fin - entree.debut).total_seconds():.3f}",
                    entree.traitees, entree.rejetees, statut, message,
                ))
            journal.flush()
