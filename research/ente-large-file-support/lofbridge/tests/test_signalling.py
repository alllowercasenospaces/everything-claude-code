"""What survives a stream copy, what is only reported, and what the notes say, on synthetic ffprobe facts."""
from lofbridge.probe import CORE_SIDE_DATA, facts_summary, hdr_signature, signalling_extras, signalling_losses, stream_notes

DOVI = {"dv_profile": 8, "dv_level": 9, "rpu_present_flag": 1, "bl_present_flag": 1, "dv_bl_signal_compatibility_id": 4}


def stream(index=0, kind="video", **kw):
    base = {"index": index, "codec_type": kind, "codec_name": "hevc" if kind == "video" else "aac",
            "codec_tag_string": "hvc1", "attached_pic": False, "side_data": []}
    return {**base, **kw}


IPHONE = {"format_name": "mov,mp4,m4a,3gp,3g2,mj2", "streams": [
    stream(0, color_transfer="arib-std-b67", rotation=-90,
           side_data=["DOVI configuration record", "Display Matrix", "Ambient viewing environment"], dovi=DOVI),
    stream(1, "audio"),
    stream(2, "data", codec_name="none", codec_tag_string="mebx")]}


def test_the_signature_holds_what_must_survive_and_nothing_else():
    sig = hdr_signature(IPHONE)
    assert len(sig) == 1 and sig[0]["rotation"] == -90 and sig[0]["side_data"] == ["Display Matrix"]
    assert "dovi" not in sig[0] and sig[0]["color_transfer"] == "arib-std-b67"
    assert {"Display Matrix", "Mastering display metadata", "Content light level metadata"} == set(CORE_SIDE_DATA)


def test_cover_art_is_not_a_video_stream_for_the_signature():
    facts = {"streams": [stream(0), stream(1, attached_pic=True)]}
    assert len(hdr_signature(facts)) == 1 and len(signalling_extras(facts)) == 1


def test_extras_list_the_dolby_vision_record_and_the_other_side_data():
    extras = signalling_extras(IPHONE)[0]
    assert extras["dovi"] == DOVI and extras["side_data"] == ["Ambient viewing environment", "DOVI configuration record"]


def test_losses_name_each_missing_item_with_its_consequence():
    clip = {"streams": [stream(0, rotation=-90, side_data=["Display Matrix"]), stream(1, "audio")]}
    losses = signalling_losses(IPHONE, clip)
    assert len(losses) == 2
    assert any("DOVI configuration record" in x and "profile 8, level 9, compatibility id 4" in x and "plain HDR" in x
               for x in losses)
    assert any("Ambient viewing environment" in x and "ffmpeg older than 7.0" in x for x in losses)
    assert signalling_losses(IPHONE, IPHONE) == []
    assert signalling_losses(clip, IPHONE) == []  # extra signalling in the clip is not a loss


def test_notes_describe_dolby_vision_data_tracks_and_unknown_audio():
    notes = stream_notes(IPHONE)
    assert any(n.startswith("Dolby Vision (profile 8, level 9, compatibility id 4)") for n in notes)
    assert any("1 data track(s) (mebx) are not copied" in n for n in notes)
    assert any("are copied when ffmpeg can write them" in n for n in stream_notes(IPHONE, copies_data_tracks=True))
    odd = {"streams": [stream(0), stream(1, "audio", codec_name="none")]}
    assert any("audio stream 1 uses a codec that ffmpeg does not know" in n for n in stream_notes(odd))
    assert stream_notes({"streams": [stream(0), stream(1, "audio")]}) == []


def test_notes_warn_about_extra_video_streams_and_stereoscopic_video():
    two = {"streams": [stream(0), stream(1)]}
    assert any("2 video streams" in n for n in stream_notes(two))
    spatial = {"streams": [stream(0, side_data=["Stereo 3D"])]}
    assert any("stereoscopic or spatial" in n for n in stream_notes(spatial))


def test_the_manifest_summary_keeps_the_dolby_vision_record_for_a_later_tool():
    summary = facts_summary(IPHONE)
    assert summary["dolby_vision"] == DOVI and summary["other_side_data"] == ["Ambient viewing environment", "DOVI configuration record"]
    assert summary["audio"] == ["aac"] and summary["video"]["rotation"] == -90
    plain = facts_summary({"streams": [stream(0)]})
    assert plain["dolby_vision"] is None and plain["other_side_data"] == []
