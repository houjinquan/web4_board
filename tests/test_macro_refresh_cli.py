import jobs.macro_refresh as job
from ingest.macro_orchestrator import (
    MACRO_DAILY_FREQUENCIES,
    MACRO_NON_DAILY_FREQUENCIES,
)


def test_parse_force_full_default_false():
    ns = job.parse_args([])
    assert ns.force_full is False
    assert ns.daily is False
    assert ns.all is False


def test_parse_force_full_flag():
    ns = job.parse_args(["--force-full"])
    assert ns.force_full is True


def test_parse_daily_and_all():
    assert job.parse_args(["--daily"]).daily is True
    assert job.parse_args(["--all"]).all is True


def test_frequencies_for_args():
    assert job.frequencies_for_args(job.parse_args([])) == MACRO_NON_DAILY_FREQUENCIES
    assert job.frequencies_for_args(job.parse_args(["--daily"])) == MACRO_DAILY_FREQUENCIES
    assert job.frequencies_for_args(job.parse_args(["--all"])) is None
