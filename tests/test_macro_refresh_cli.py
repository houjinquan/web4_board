import jobs.macro_refresh as job


def test_parse_force_full_default_false():
    ns = job.parse_args([])
    assert ns.force_full is False


def test_parse_force_full_flag():
    ns = job.parse_args(["--force-full"])
    assert ns.force_full is True
