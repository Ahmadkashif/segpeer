# Status: done

- **Tests:** `uv run pytest` gives `18 passed`, run from a clean copy without the downloaded reports.
- **Demo:** `uv run segpeer demo`, offline, under a second after install.
- **Checked:** 2026-12-31.

| # | Acceptance criterion | Evidence |
|---|---|---|
| 1 | Files are read as published | `test_reads_a_file_with_titles_split_over_rows`, `test_customer_classes_are_not_mixed_up`, `test_figures_that_do_not_add_up_are_dropped_and_counted`. All 190 monthly files from 2011-01 to 2026-10 were read, with no gap |
| 2 | Name spellings are joined | `test_spellings_of_one_broker_are_joined` |
| 3 | Later data never changes a forecast | `test_later_months_never_change_a_forecast` |
| 4 | The 90% range is checked against two baselines | `study/results.json`, table in the README |
| 5 | Only falls that are rare for that broker | `test_a_broker_that_always_swings_is_not_flagged_for_a_swing`, `test_coming_back_from_a_spike_is_not_a_fall` |
| 6 | Each flag names its side and its peers | `test_a_sudden_fall_is_flagged_with_its_side`, `test_when_most_brokers_fall_the_flag_says_so` |
| 7 | Flagged falls against the largest falls | `study/results.json`, table in the README |

The tests use made-up brokers. All measured results come from the real CFTC files.

## Known gaps

- Month-end data only, and too few real shortfalls to test a warning on.
- The lead over the fairest simple rule for flagged falls is modest and rests on a small number of flags.
- The rule that ignores returns from one-month spikes was added after the first look at the test years.
- A merger or a new name starts a new history.
