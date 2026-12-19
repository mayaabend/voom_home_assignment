# Author search: choosing the model

The author search uses Claude Opus 5.5. This page records the comparison with the cheaper Claude Sonnet 5.5,
run on 19 December 2026.

## Method

`make evaluate-authors` gives both models the same 18 authors, with the instructions the app uses:

- **12 real bylines** from stored articles, with their own publisher. The report prints each profile and its
  sources, so that a person can check them.
- **6 mismatched pairs:** real authors with a publisher they are not known to write for. Any profile here
  counts as a wrong match.

## Results

| | Opus 5.5 | Sonnet 5.5 |
|---|---|---|
| Profiles given for mismatched pairs (fewer is better) | 0 of 6 | 0 of 6 |
| Real authors found | 11 of 12 | 9 of 12 |
| Failed searches | 0 | 0 |
| Cost of the run | $1.78 | $0.84 |
| Cost per author | about $0.10 | about $0.05 |

The models differed on two authors, and only Opus gave a profile for either:

- **Yudhvir Rana, The Times of India:** supported by a Muck Rack profile.
- **Kyle Matthews, Yahoo Entertainment:** supported only by Yahoo articles, not by a staff or author page, so
  this is weaker evidence.

Neither model found Ahamed Ali of The Times of India.

## Decision

**Opus 5.5 was kept.** It found more authors with no wrong match on the mismatched pairs. Each answer is
saved, so the extra $0.05 is paid once per author and publisher. With thousands of new authors a month,
Sonnet would be worth considering again.

## Limits

- This was one run on 18 authors, so a difference of two could be chance.
- The profiles of real authors were compared using their summaries and links. The linked pages were not opened.
- Costs assume $0.01 per web search, plus the token prices in `evaluate_author_search.py`.
