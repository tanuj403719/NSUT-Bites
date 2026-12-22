import unicodedata


# Makes a name comparable: Unicode NFKC, lower case (casefold), trimmed, single spaces.
# "  Main   GATE pickup " and "main gate pickup" give the same result.
def normalize_name(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())
