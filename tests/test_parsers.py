from pathlib import Path

import pytest

from pyvm201 import TimerAction, TimerProgram, Vm201Data, Vm201Names, Vm201ParseError
from pyvm201.parsers import parse_names, parse_state

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_complete_names_without_row_order_dependency() -> None:
    names = parse_names((FIXTURES / "names_valid.html").read_text(encoding="utf-8"))

    assert names.outputs == (
        "verwarming badk",
        "wandverlichting",
        "centr glvl L",
        "centr glvl H",
        "centr vdp L",
        "centr vdp H",
        "Tuin verlichting",
        "Relay 8",
    )
    assert names.input_name == "Alarm contact"


def test_duplicate_text_labels_remain_separate_channels() -> None:
    html = "".join(
        f'<p>Output {index}:<input name="name_{index}" value="same"></p>'
        for index in range(1, 9)
    )
    html += '<p>Input:<input name="input_name" value="same"></p>'

    assert parse_names(html).outputs == ("same",) * 8


def test_self_closing_name_fields_are_parsed() -> None:
    html = "".join(
        (
            f"<p>Output {index}:"
            f'<input name="output_name_{index}" value="Relay {index}" /></p>'
        )
        for index in range(1, 9)
    )
    html += '<p>Input:<input name="input_name" value="Input" /></p>'

    assert parse_names(html) == Vm201Names(
        tuple(f"Relay {index}" for index in range(1, 9)), "Input"
    )


@pytest.mark.parametrize(
    ("html", "message"),
    [
        ("", "empty"),
        ('<p>Output 1:<input name="output_1" value="A"></p>', "Missing output"),
        (
            "".join(
                f'<p>Output {index}:<input name="output_{index}" value="A"></p>'
                for index in range(1, 9)
            )
            + '<p>Input:<input name="input_name" value="A"></p>'
            + '<p>Output 7:<input name="output_7" value="B"></p>',
            "Duplicate Output",
        ),
        (
            "".join(
                (
                    f"<p>Output {index}:"
                    f'<input name="output_{7 if index == 8 else index}" value="A"></p>'
                )
                for index in range(1, 9)
            )
            + '<p>Input:<input name="input_name" value="A"></p>',
            "Ambiguous",
        ),
    ],
)
def test_parse_names_rejects_incomplete_or_ambiguous_maps(
    html: str, message: str
) -> None:
    with pytest.raises(Vm201ParseError, match=message):
        parse_names(html)


def test_parse_state_maps_every_output_timer_and_input() -> None:
    outputs, input_state = parse_state(
        (FIXTURES / "status_valid.xml").read_text(encoding="utf-8")
    )

    assert [output.is_on for output in outputs] == [
        True,
        False,
        True,
        False,
        True,
        False,
        True,
        False,
    ]
    assert [output.timer_running for output in outputs] == [
        False,
        True,
        False,
        True,
        False,
        True,
        False,
        True,
    ]
    assert input_state.is_active


def test_names_round_trip_cache_data() -> None:
    names = Vm201Names(
        (
            "Relay 1",
            "Relay 2",
            "Relay 3",
            "Relay 4",
            "Relay 5",
            "Relay 6",
            "Relay 7",
            "Relay 8",
        ),
        "Input",
    )

    assert Vm201Names.from_dict(names.as_dict()) == names


def test_timer_program_round_trips_legacy_store_shape() -> None:
    program = TimerProgram(
        slot=28,
        channel_index=7,
        name="Garden pulse",
        enabled=False,
        schedule="weekend",
        weekday=None,
        hour=23,
        minute=59,
        action=TimerAction.PULSE,
        pulse_duration=10,
        pulse_unit="s",
    )

    assert TimerProgram.from_dict(program.as_dict()) == program
    schedules = Vm201Data(timer_programs=(program,)).schedules_for_channel(7)
    assert schedules[0].as_dict() == {
        "slot": 28,
        "channel": 8,
        "day": "weekend",
        "time": "23:59",
        "action": "pulse",
    }
