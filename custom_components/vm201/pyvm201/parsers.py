"""Side-effect-free parsers for VM201 HTML responses."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from xml.etree import ElementTree

from .errors import Vm201ParseError
from .models import InputState, OutputState, Vm201Names

_OUTPUT_FIELD = re.compile(
    r"(?:output|out|o(?:name)?)[\s_.\-\[\]]*([1-8])\b", re.IGNORECASE
)
_OUTPUT_TEXT = re.compile(r"\boutput\s*([1-8])\b", re.IGNORECASE)
_INPUT_FIELD = re.compile(r"(?:^|[\s_.\-\[])input(?:name)?\b", re.IGNORECASE)


class _NamesHtmlParser(HTMLParser):
    """Collect explicitly associated form rows without relying on row order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._active_tag: str | None = None
        self._depth = 0
        self._text: list[str] = []
        self._inputs: list[dict[str, str | None]] = []
        self.rows: list[tuple[str, list[dict[str, str | None]]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized_tag = tag.lower()
        if self._active_tag is None and normalized_tag in {"p", "tr", "fieldset"}:
            self._active_tag = normalized_tag
            self._depth = 1
            self._text = []
            self._inputs = []
            return
        if self._active_tag is not None:
            if normalized_tag == "input":
                self._inputs.append(dict(attrs))
            elif normalized_tag not in {
                "area",
                "base",
                "br",
                "col",
                "embed",
                "hr",
                "img",
                "link",
                "meta",
                "param",
                "source",
                "track",
                "wbr",
            }:
                self._depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self._active_tag is None:
            return
        self._depth -= 1
        if self._depth == 0 and tag.lower() == self._active_tag:
            self.rows.append(
                (" ".join("".join(self._text).split()), tuple(self._inputs))
            )
            self._active_tag = None
            self._text = []
            self._inputs = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._active_tag is not None and tag.lower() == "input":
            self._inputs.append(dict(attrs))
            return
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self._active_tag is not None:
            self._text.append(data)


def parse_names(html: str) -> Vm201Names:
    """Parse all eight output labels and the input label atomically."""
    if not html.strip():
        raise Vm201ParseError("Manage names page is empty")
    parser = _NamesHtmlParser()
    parser.feed(html)
    parsed: dict[int, str] = {}
    input_name: str | None = None

    for label_text, inputs in parser.rows:
        for form_input in inputs:
            field = f"{form_input.get('name', '')} {form_input.get('id', '')}"
            output_from_text = _OUTPUT_TEXT.search(label_text)
            output_from_field = _OUTPUT_FIELD.search(field)
            output_number = _resolve_output_number(
                output_from_text, output_from_field, label_text
            )
            if output_number is not None:
                if output_number in parsed:
                    raise Vm201ParseError(f"Duplicate Output {output_number} field")
                parsed[output_number] = _clean_name(
                    form_input.get("value"), f"Relay {output_number}"
                )
                continue

            is_input = bool(re.search(r"\binput\b", label_text, re.IGNORECASE)) or bool(
                _INPUT_FIELD.search(field)
            )
            if is_input:
                if input_name is not None:
                    raise Vm201ParseError("Duplicate input name field")
                input_name = _clean_name(form_input.get("value"), "Input")

    missing = [str(index) for index in range(1, 9) if index not in parsed]
    if missing:
        raise Vm201ParseError(f"Missing output name field(s): {', '.join(missing)}")
    if input_name is None:
        raise Vm201ParseError("Missing input name field")
    return Vm201Names(
        tuple(parsed[index] for index in range(1, 9)),
        input_name,
    )


def _resolve_output_number(
    from_text: re.Match[str] | None,
    from_field: re.Match[str] | None,
    label_text: str,
) -> int | None:
    text_number = int(from_text.group(1)) if from_text else None
    field_number = int(from_field.group(1)) if from_field else None
    if (
        text_number is not None
        and field_number is not None
        and text_number != field_number
    ):
        raise Vm201ParseError(
            f"Ambiguous output identity in field labelled {label_text!r}"
        )
    if text_number is None and field_number is None:
        return None
    return text_number or field_number


def _clean_name(value: str | None, fallback: str) -> str:
    if value is None:
        raise Vm201ParseError(f"Name field for {fallback} is missing a value")
    cleaned = value.strip()
    return cleaned or fallback


def parse_state(xml_or_html: str) -> tuple[tuple[OutputState, ...], InputState]:
    """Parse the VM201 status XML/HTML response."""
    if not xml_or_html.strip():
        raise Vm201ParseError("VM201 status response is empty")
    try:
        root = ElementTree.fromstring(xml_or_html)
        leds = root.findall(".//leds/led")
        timer_nodes = root.findall(".//timers/timer")
        input_nodes = root.findall(".//input")
        raw_outputs = [node.text or "" for node in leds]
        raw_timers = [node.text or "" for node in timer_nodes]
        raw_input = input_nodes[-1].text if input_nodes else None
    except ElementTree.ParseError:
        raw_outputs = re.findall(r"<led\b[^>]*>([^<]*)</led\s*>", xml_or_html, re.I)
        timer_block = re.search(
            r"<timers\b[^>]*>(.*?)</timers\s*>", xml_or_html, re.I | re.S
        )
        raw_timers = (
            re.findall(r"<timer\b[^>]*>([^<]*)</timer\s*>", timer_block.group(1), re.I)
            if timer_block
            else []
        )
        match = re.search(
            r"<(?:input|status-input)\b[^>]*>([^<]*)</(?:input|status-input)\s*>",
            xml_or_html,
            re.I,
        )
        raw_input = match.group(1) if match else None

    if len(raw_outputs) < 8:
        raise Vm201ParseError("VM201 status response contains fewer than eight outputs")
    if any(value.strip() not in {"0", "1"} for value in raw_outputs[:8]):
        raise Vm201ParseError("VM201 status response contains an invalid output value")
    if raw_timers and len(raw_timers) != len(raw_outputs[:8]):
        raise Vm201ParseError("VM201 status response has an inconsistent timer mask")
    if raw_timers and any(value.strip() not in {"0", "1"} for value in raw_timers):
        raise Vm201ParseError("VM201 status response contains an invalid timer value")
    outputs = tuple(
        OutputState(
            index,
            raw_outputs[index].strip() == "1",
            bool(raw_timers) and raw_timers[index].strip() == "1",
        )
        for index in range(8)
    )
    if raw_input is None:
        raise Vm201ParseError("VM201 status response is missing its input value")
    else:
        normalized = raw_input.strip()
        if normalized not in {"0", "1"}:
            raise Vm201ParseError(
                "VM201 status response contains an invalid input value"
            )
        input_active = normalized == "1"
    return outputs, InputState(input_active)
