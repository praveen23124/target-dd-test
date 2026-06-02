# ─────────────────────────────────────────
# CONFIG — edit these values before running
# ─────────────────────────────────────────

EMAIL    = "CEAI0001@CentAIT.onmicrosoft.com"
PASSWORD = "C6@iTe8$t@542)"
BASE_URL = "https://caitdev.centella.ai"

# CSV file path (relative to project root)
UNIPROT_CSV = "uniprot_ids.csv"

# Number of runs — how many UniProt IDs to test.
# - Set to None to run ALL IDs in the CSV once.
# - Set to a number e.g. 10 to run first 10 IDs.
# - If number > CSV size, IDs will cycle (wrap around).
NUM_RUNS = 1

# Tab load timeout in seconds
TAB_LOAD_TIMEOUT_S = 60
