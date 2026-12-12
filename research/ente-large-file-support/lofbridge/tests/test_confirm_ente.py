"""Oracle for the Ente confirmation helper and the confirm exit-code contract."""
import base64
import hashlib
import json
import sys

import pytest

from lofbridge.adapters.base import ClipMeta, IntegrityError
from lofbridge.adapters.command import CommandSink
from lofbridge.confirm_ente import blake2b_b64, judge, listing_items, main, stored_size

H = base64.b64encode(hashlib.blake2b(b"clip", digest_size=64).digest()).decode()


def test_stored_size_adds_17_bytes_per_4mib_chunk():
    assert stored_size(0) == 0
    assert stored_size(1) == 18
    assert stored_size(4 * 1024 * 1024) == 4 * 1024 * 1024 + 17
    assert stored_size(4 * 1024 * 1024 + 1) == 4 * 1024 * 1024 + 1 + 34
    assert stored_size(9_800_000_000) == 9_800_000_000 + 17 * 2337


def test_blake2b_is_the_base64_of_the_512_bit_digest(tmp_path):
    f = tmp_path / "c.mov"
    f.write_bytes(b"clip")
    assert blake2b_b64(f) == H and len(base64.b64decode(H)) == 64


def test_listing_may_be_a_list_or_wrapped():
    assert listing_items([{"name": "a"}, 3]) == [{"name": "a"}]
    assert listing_items({"files": [{"name": "a"}], "count": 1}) == [{"name": "a"}]
    assert listing_items({"oops": 1}) == []


def test_judge_confirms_only_when_name_hash_and_size_all_match():
    items = [{"id": 7, "name": "X.part01of02.MOV", "hash": H, "sizeBytes": 123}]
    assert judge(items, name="X.part01of02.MOV", hash_b64=H, size=123)[0] == 0
    assert judge(items, name="X.part02of02.MOV", hash_b64=H, size=123)[0] == 1  # not there yet
    assert judge(items, name="X.part01of02.MOV", hash_b64="other", size=123)[0] == 2  # integrity problem
    assert judge(items, name="X.part01of02.MOV", hash_b64=H, size=124)[0] == 2


def test_cli_contract(tmp_path, capsys):
    listing = tmp_path / "l.json"
    listing.write_text(json.dumps([{"id": 1, "name": "A.MOV", "hash": H, "sizeBytes": 22}]))
    base = ["--album", "Videos", "--listing-json", str(listing), "--hash", H, "--size", "22"]
    assert main(["--name", "A.MOV", *base]) == 0
    assert main(["--name", "B.MOV", *base]) == 1
    assert main(["--name", "A.MOV", "--album", "Videos", "--listing-json", str(listing), "--hash", "x", "--size", "22"]) == 2
    assert main(["--name", "A.MOV", "--album", "Videos"]) == 3  # no hash or size: usage error
    f = tmp_path / "c.mov"
    f.write_bytes(b"clip")
    assert main(["--name", "A.MOV", "--album", "Videos", "--file", str(f), "--print"]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == {"hash": H, "stored_size": 4 + 17}


def test_command_sink_maps_exit_codes(tmp_path):
    script = tmp_path / "confirm.py"
    script.write_text("import sys; sys.exit(int(sys.argv[1]))")
    clip = ClipMeta("a", "A.MOV", "A.MOV", 1, 1, 4, "s" * 64, blake2b=H)
    def sink(code):
        return CommandSink(upload=["true"], confirm=[sys.executable, str(script), str(code)])
    assert sink(0).confirm("r", clip) is True
    assert sink(1).confirm("r", clip) is False
    with pytest.raises(IntegrityError):
        sink(2).confirm("r", clip)
    with pytest.raises(Exception) as e:
        sink(5).confirm("r", clip)
    assert not isinstance(e.value, IntegrityError)


def test_print_needs_only_the_file_and_judging_needs_a_name_and_an_album(tmp_path, capsys):
    """RUNBOOK step 5 calibrates the hash with `--print --file CLIP` before any album or clip name exists."""
    f = tmp_path / "c.mov"
    f.write_bytes(b"clip")
    assert main(["--print", "--file", str(f)]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == {"hash": H, "stored_size": 4 + 17}
    listing = tmp_path / "l.json"
    listing.write_text(json.dumps([{"id": 1, "name": "A.MOV", "hash": H, "sizeBytes": 22}]))
    judge_args = ["--listing-json", str(listing), "--hash", H, "--size", "22"]
    assert main([*judge_args, "--album", "Videos"]) == 3  # no --name: never "confirmed", never "not yet"
    assert main([*judge_args, "--name", "A.MOV"]) == 3  # no --album
    assert "need --name and --album" in capsys.readouterr().err


def test_a_usage_error_or_a_broken_listing_is_exit_3_never_not_yet_or_mismatch(tmp_path, capsys):
    """Exit 1 means 'not yet' and exit 2 quarantines the asset as a mismatch; an error must be neither."""
    with pytest.raises(SystemExit) as e:  # argparse's own exit code for a bad option is 2
        main(["--name", "A.MOV", "--album", "Videos", "--hash", H, "--size", "22", "--no-such-option"])
    assert e.value.code == 3
    with pytest.raises(SystemExit) as e:
        main(["--name", "A.MOV", "--album", "Videos", "--hash", H, "--size", "twenty-two"])
    assert e.value.code == 3
    listing = tmp_path / "l.json"
    listing.write_text(json.dumps([{"id": 1, "name": "A.MOV", "hash": H, "sizeBytes": "not a number"}]))
    assert main(["--name", "A.MOV", "--album", "Videos", "--listing-json", str(listing), "--hash", H, "--size", "22"]) == 3
    assert "could not judge" in capsys.readouterr().err
