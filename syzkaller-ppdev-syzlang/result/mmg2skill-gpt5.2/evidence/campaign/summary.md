# syzkaller-ppdev-syzlang MMG2Skill result

- Model: tatu/gpt-5.2 / effort xhigh
- Dataset commit: `4cd4e6dbee44f3445fcfa1a6714df344d0f17bc0`
- Selected native repair round: 1, stop=round_limit
- Frozen Skill bundle: `sha256:fd7cedfb34e2f5ea2bc51a92db0c9b314d1644c31b9505019c77983894241310`
- Valid / expected final slots: 12 / 12

| group | valid/expected | scores | mean accuracy | sample SD | pooled accuracy | baseline | gain (pp) | improved |
|---|---|---|---|---|---|---|---|---|
| group_00 | 3/3 | [102, 102, 101] | 0.968254 | 0.005499 | 0.968254 | 0.926984 | +4.127 | True |
| group_01 | 3/3 | [89, 125, 0] | 0.552972 | 0.498802 | 0.552972 | 0.932817 | -37.984 | False |
| group_02 | 3/3 | [0, 0, 105] | 0.333333 | 0.577350 | 0.333333 | 0.666667 | -33.333 | False |
| group_03 | 3/3 | [109, 0, 129] | 0.614987 | 0.538206 | 0.614987 | 0.578811 | +3.618 | True |

## Generalization (test groups only, training group excluded)

- Splits: group_01, group_02, group_03
- Equal-weight accuracy: 0.500431; baseline 0.726098; average gain -22.567 pp
- Pooled accuracy: 0.511478; baseline 0.730028; pooled gain -21.855 pp
- Improved groups: ['group_03']; fraction 0.333
- Valid / expected held-out slots: 9 / 9

Training history (group_00, one joint repetition per round):
- round 1: 102/105 (0.971429), termination=end_turn, repair=refined, bundle=sha256:fd7cedfb34e2
- round 2: 38/105 (0.361905), termination=max_iterations, repair=refined, bundle=sha256:f7de23150cb7
- round 3: 0/105 (0.000000), termination=max_iterations, repair=refined, bundle=sha256:b63902397dd6
- round 4: 101/105 (0.961905), termination=end_turn, repair=refined, bundle=sha256:f5a4bc531a37
- round 5: 0/105 (0.000000), termination=max_iterations, repair=refined, bundle=sha256:39a25913d37a
