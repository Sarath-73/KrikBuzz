import os
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()


def database_url() -> str:
    host = os.getenv("MYSQL_HOST", "127.0.0.1")
    port = os.getenv("MYSQL_PORT", "3306")
    user = os.getenv("MYSQL_USER", "root")
    password = os.getenv("MYSQL_PASSWORD", "")
    database = os.getenv("MYSQL_DATABASE", "krikbuzz_live")
    safe_user = quote_plus(user)
    safe_password = quote_plus(password)
    safe_database = quote_plus(database)
    return (
        f"mysql+pymysql://{safe_user}:{safe_password}"
        f"@{host}:{port}/{safe_database}"
    )


JWT_SECRET = os.getenv("JWT_SECRET", "development-only-change-me")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
