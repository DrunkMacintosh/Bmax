import pytest
from sqlalchemy import create_engine

import db


@pytest.fixture
def sqlite_engine():
    engine = create_engine("sqlite://")
    db.init_db(engine)
    return engine
