import pytest

from oth.db.influxdb import InfluxDBDatabase


@pytest.fixture
def db(make_config) -> InfluxDBDatabase:
    make_config(
        {
            "OTHCTL_MACHINE_NAME": "basic",
            "OTHCTL_SYSTEM_LOG_TAG": "myruntag",
            "OTHCTL_SCHEDULER_TYPE": "slurm",
            "OTHCTL_USE_CONFIG_FILE": "0",
            "OTHCTL_INFLUXDB_DRY_RUN": "1",
        }
    )
    return InfluxDBDatabase(
        "http://myserver2.com:2345/api/v2/write?bucket=bucket2&org=org2&precision=ns",
        "test!token1==",
    )


def test_parsed_values(db: InfluxDBDatabase) -> None:
    assert (
        db.uri
        == "http://myserver2.com:2345/api/v2/write?bucket=bucket2&org=org2&precision=ns"
    )
    assert db.token == "test!token1=="

    assert db.url == "http://myserver2.com:2345"
    assert db.bucket == "bucket2"
    assert db.org == "org2"
    assert db.precision == "ns"
    assert db.dryrun == "1"
