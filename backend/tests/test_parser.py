from datetime import UTC, datetime, timedelta

from grovelet.capture.parser import Capture, parse_phrase

# 2026-11-29 is a Sunday.
NOW = datetime(2026, 11, 29, 10, 0, tzinfo=UTC)


def test_tomorrow_with_time() -> None:
    result = parse_phrase("завтра в 15 стоматолог", NOW)

    assert result == Capture(
        "event", "стоматолог", datetime(2026, 11, 30, 15, 0, tzinfo=UTC), False
    )


def test_tomorrow_with_minutes() -> None:
    result = parse_phrase("завтра в 15:30 стоматолог", NOW)

    assert result == Capture(
        "event", "стоматолог", datetime(2026, 11, 30, 15, 30, tzinfo=UTC), False
    )


def test_mixed_language() -> None:
    result = parse_phrase("завтра в 15 dentist", NOW)

    assert result.kind == "event"
    assert result.title == "dentist"


def test_weekday_ru() -> None:
    result = parse_phrase("в пятницу в 15 встреча", NOW)

    assert result.kind == "event"
    assert result.starts_at == datetime(2026, 12, 4, 15, 0, tzinfo=UTC)
    assert result.title == "встреча"


def test_next_weekday_en_defaults_to_nine_and_asks() -> None:
    result = parse_phrase("next mon standup", NOW)

    assert result.kind == "event"
    assert result.starts_at == datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
    assert result.needs_confirmation
    assert result.title == "standup"


def test_next_weekday_ru_uses_first_upcoming_occurrence() -> None:
    result = parse_phrase("следующий понедельник в 15 встреча", NOW)

    expected = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
    assert result == Capture("event", "встреча", expected, False)


def test_next_same_weekday_wraps_one_week() -> None:
    result = parse_phrase("next sunday at 3pm meeting", NOW)

    expected = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
    assert result == Capture("event", "meeting", expected, False)


def test_relative_hours_ru() -> None:
    result = parse_phrase("через 2 часа звонок", NOW)

    assert result.kind == "event"
    assert result.starts_at == NOW + timedelta(hours=2)
    assert result.title == "звонок"


def test_relative_minutes_en() -> None:
    result = parse_phrase("in 30 minutes call", NOW)

    assert result.kind == "event"
    assert result.starts_at == NOW + timedelta(minutes=30)
    assert result.title == "call"


def test_pm_time() -> None:
    result = parse_phrase("at 3pm meeting", NOW)

    assert result.kind == "event"
    assert result.starts_at == datetime(2026, 11, 29, 15, 0, tzinfo=UTC)
    assert not result.needs_confirmation


def test_passed_time_today_asks_confirmation() -> None:
    result = parse_phrase("в 9 звонок", NOW)

    assert result.kind == "event"
    assert result.needs_confirmation
    assert result.reason == "time already passed today"


def test_note_commands_without_date_or_time_do_not_create_captures() -> None:
    for phrase in ("запомни: идея про рощу", "remember: buy milk"):
        result = parse_phrase(phrase, NOW)
        assert result.kind == "unknown"
        assert result.starts_at is None
        assert result.needs_confirmation


def test_note_prefix_with_date_and_time_does_not_override_event() -> None:
    result = parse_phrase("запомни: завтра в 15 позвонить", NOW)

    assert result.kind == "event"
    assert result.starts_at == datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
    assert not result.needs_confirmation


def test_no_date_or_time_is_unknown() -> None:
    result = parse_phrase("просто мысль", NOW)

    assert result.kind == "unknown"
    assert result.needs_confirmation


def test_empty_phrase() -> None:
    assert parse_phrase("   ", NOW).kind == "unknown"


def test_invalid_hour_is_not_parsed() -> None:
    result = parse_phrase("в 25 встреча", NOW)

    assert result.kind == "unknown"


def test_tomorrow_at_midnight_uses_next_calendar_date() -> None:
    result = parse_phrase("tomorrow at 12am maintenance", NOW)

    assert result.kind == "event"
    assert result.starts_at == datetime(2026, 11, 30, 0, 0, tzinfo=UTC)
    assert not result.needs_confirmation


def test_exact_weekdays_ru_short() -> None:
    for days, form in enumerate(("пн", "вт", "ср", "чт", "пт", "сб", "вс"), 1):
        result = parse_phrase(f"в {form} в 15 встреча", NOW)
        assert result.kind == "event"
        assert result.starts_at == (NOW + timedelta(days=days)).replace(hour=15)
        assert result.title == "встреча"
        assert not result.needs_confirmation


def test_additional_english_weekday_forms() -> None:
    for form, days in (("tues", 2), ("thur", 4), ("thurs", 4)):
        result = parse_phrase(f"on {form} at 3pm meeting", NOW)
        assert result.kind == "event"
        assert result.starts_at == (NOW + timedelta(days=days)).replace(hour=15)
        assert result.title == "meeting"


def test_one_missing_or_replaced_letter_in_day_word_needs_confirmation() -> None:
    for token in ("пслезавтра", "послезаптра"):
        result = parse_phrase(f"{token} в 15 встреча", NOW)
        assert result.kind == "event"
        assert result.starts_at == (NOW + timedelta(days=2)).replace(hour=15)
        assert result.title == "встреча"
        assert result.needs_confirmation


def test_two_missing_letters_are_not_a_date_match() -> None:
    result = parse_phrase("послезафра встреча", NOW)
    assert result.kind == "unknown"


def test_one_missing_letter_in_weekday_needs_confirmation() -> None:
    result = parse_phrase("в пяницу в 15 встреча", NOW)
    assert result.kind == "event"
    assert result.starts_at == (NOW + timedelta(days=5)).replace(hour=15)
    assert result.title == "встреча"
    assert result.needs_confirmation


def test_one_missing_letter_in_interval_unit_needs_confirmation() -> None:
    result = parse_phrase("через 15 минт звонок", NOW)
    assert result.kind == "event"
    assert result.starts_at == NOW + timedelta(minutes=15)
    assert result.title == "звонок"
    assert result.needs_confirmation


def test_each_letter_of_relative_day_may_be_omitted_or_replaced() -> None:
    word = "послезавтра"
    expected = (NOW + timedelta(days=2)).replace(hour=15)
    for position in range(len(word)):
        prefix, suffix = word[:position], word[position + 1 :]
        for typo in (prefix + suffix, prefix + "щ" + suffix):
            result = parse_phrase(f"{typo} в 15 встреча", NOW)
            assert result.kind == "event"
            assert result.starts_at == expected, typo
            assert result.title == "встреча"
            assert result.needs_confirmation


def test_interval_hour_word_may_omit_one_letter() -> None:
    result = parse_phrase("через 1 чс звонок", NOW)
    assert result.kind == "event"
    assert result.starts_at == NOW + timedelta(hours=1)
    assert result.title == "звонок"
    assert result.needs_confirmation
