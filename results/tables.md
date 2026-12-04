## Condition means — LLM agents

| condition         |   dwell_min |   talk_acts |   partners |   reciprocal_ties |   phone_share |   belonging |   return_likelihood |   n |   left_voluntarily_% |
|:------------------|------------:|------------:|-----------:|------------------:|--------------:|------------:|--------------------:|----:|---------------------:|
| baseline          |       97.08 |        5.75 |       2.08 |              1.75 |          0.14 |        4.29 |                5.17 |  24 |                29.17 |
| low_social_media  |       95.83 |        6.75 |       2.67 |              2.33 |          0    |        4.46 |                5.46 |  24 |                16.67 |
| high_social_media |      100    |        5.21 |       1.92 |              1.83 |          0.31 |        4.12 |                5    |  24 |                20.83 |
| few_friends       |       97.5  |        6.08 |       2.25 |              2.08 |          0.08 |        4.67 |                5.42 |  24 |                20.83 |
| many_friends      |      100.42 |        5.92 |       2.58 |              2.42 |          0.11 |        4.46 |                5.25 |  24 |                16.67 |
| barista_host      |       99.58 |        5.71 |       2.5  |              2    |          0.11 |        4.67 |                5.5  |  24 |                25    |
| high_sm+barista   |      100.83 |        5.12 |       1.5  |              1.42 |          0.3  |        4.42 |                5.46 |  24 |                16.67 |


## Condition means — rule-based baseline

| condition         |   dwell_min |   talk_acts |   partners |   reciprocal_ties |   phone_share |   belonging |   return_likelihood |   n |   left_voluntarily_% |
|:------------------|------------:|------------:|-----------:|------------------:|--------------:|------------:|--------------------:|----:|---------------------:|
| baseline          |       70.58 |        1.36 |       0.52 |              0.3  |          0.22 |        3.31 |                4.78 | 240 |                58.33 |
| low_social_media  |       79.54 |        2.16 |       0.82 |              0.49 |          0.08 |        3.82 |                5.11 | 240 |                49.58 |
| high_social_media |       59.42 |        0.6  |       0.26 |              0.15 |          0.49 |        2.72 |                4.36 | 240 |                72.92 |
| few_friends       |       69.29 |        1.28 |       0.53 |              0.31 |          0.22 |        3.28 |                4.75 | 240 |                59.17 |
| many_friends      |       71.29 |        1.6  |       0.57 |              0.36 |          0.22 |        3.44 |                4.84 | 240 |                57.92 |
| barista_host      |       72.33 |        1.78 |       0.63 |              0.4  |          0.21 |        3.55 |                4.92 | 240 |                58.33 |
| high_sm+barista   |       60.88 |        0.66 |       0.38 |              0.22 |          0.48 |        2.83 |                4.41 | 240 |                72.08 |


## Paired effects vs baseline (LLM agents; same persona & seed)

| condition         | metric      |   mean_diff |   ci95 |     p |   n_pairs |
|:------------------|:------------|------------:|-------:|------:|----------:|
| low_social_media  | dwell_min   |      -1.25  |  9.009 | 0.788 |        24 |
| low_social_media  | talk_acts   |       1     |  0.698 | 0.01  |        24 |
| low_social_media  | phone_share |      -0.141 |  0.063 | 0     |        24 |
| low_social_media  | belonging   |       0.167 |  0.281 | 0.257 |        24 |
| high_social_media | dwell_min   |       2.917 |  4.168 | 0.183 |        24 |
| high_social_media | talk_acts   |      -0.542 |  0.688 | 0.136 |        24 |
| high_social_media | phone_share |       0.169 |  0.077 | 0     |        24 |
| high_social_media | belonging   |      -0.167 |  0.347 | 0.357 |        24 |
| few_friends       | dwell_min   |       0.417 |  5.955 | 0.892 |        24 |
| few_friends       | talk_acts   |       0.333 |  0.685 | 0.35  |        24 |
| few_friends       | phone_share |      -0.056 |  0.051 | 0.041 |        24 |
| few_friends       | belonging   |       0.375 |  0.388 | 0.071 |        24 |
| many_friends      | dwell_min   |       3.333 |  4.518 | 0.162 |        24 |
| many_friends      | talk_acts   |       0.167 |  0.536 | 0.548 |        24 |
| many_friends      | phone_share |      -0.031 |  0.037 | 0.118 |        24 |
| many_friends      | belonging   |       0.167 |  0.327 | 0.328 |        24 |
| barista_host      | dwell_min   |       2.5   |  4.9   | 0.328 |        24 |
| barista_host      | talk_acts   |      -0.042 |  1.011 | 0.936 |        24 |
| barista_host      | phone_share |      -0.026 |  0.043 | 0.237 |        24 |
| barista_host      | belonging   |       0.375 |  0.33  | 0.036 |        24 |
| high_sm+barista   | dwell_min   |       3.75  |  5.51  | 0.195 |        24 |
| high_sm+barista   | talk_acts   |      -0.625 |  0.816 | 0.147 |        24 |
| high_sm+barista   | phone_share |       0.159 |  0.063 | 0     |        24 |
| high_sm+barista   | belonging   |       0.125 |  0.272 | 0.377 |        24 |


## Paired effects vs baseline (rule baseline)

| condition         | metric      |   mean_diff |   ci95 |     p |   n_pairs |
|:------------------|:------------|------------:|-------:|------:|----------:|
| low_social_media  | dwell_min   |       8.958 |  6.008 | 0.004 |       240 |
| low_social_media  | talk_acts   |       0.804 |  0.478 | 0.001 |       240 |
| low_social_media  | phone_share |      -0.14  |  0.028 | 0     |       240 |
| low_social_media  | belonging   |       0.517 |  0.277 | 0     |       240 |
| high_social_media | dwell_min   |     -11.167 |  5.968 | 0     |       240 |
| high_social_media | talk_acts   |      -0.762 |  0.34  | 0     |       240 |
| high_social_media | phone_share |       0.271 |  0.039 | 0     |       240 |
| high_social_media | belonging   |      -0.588 |  0.232 | 0     |       240 |
| few_friends       | dwell_min   |      -1.292 |  1.302 | 0.053 |       240 |
| few_friends       | talk_acts   |      -0.079 |  0.121 | 0.202 |       240 |
| few_friends       | phone_share |       0.002 |  0.004 | 0.414 |       240 |
| few_friends       | belonging   |      -0.033 |  0.066 | 0.326 |       240 |
| many_friends      | dwell_min   |       0.708 |  2.458 | 0.573 |       240 |
| many_friends      | talk_acts   |       0.246 |  0.186 | 0.01  |       240 |
| many_friends      | phone_share |      -0.002 |  0.008 | 0.7   |       240 |
| many_friends      | belonging   |       0.129 |  0.094 | 0.007 |       240 |
| barista_host      | dwell_min   |       1.75  |  6.345 | 0.589 |       240 |
| barista_host      | talk_acts   |       0.417 |  0.443 | 0.067 |       240 |
| barista_host      | phone_share |      -0.007 |  0.03  | 0.636 |       240 |
| barista_host      | belonging   |       0.246 |  0.306 | 0.117 |       240 |
| high_sm+barista   | dwell_min   |      -9.708 |  6.155 | 0.002 |       240 |
| high_sm+barista   | talk_acts   |      -0.7   |  0.37  | 0     |       240 |
| high_sm+barista   | phone_share |       0.26  |  0.037 | 0     |       240 |
| high_sm+barista   | belonging   |      -0.475 |  0.253 | 0     |       240 |


## OLS: dwell_min ~ attributes (LLM, baseline condition, HC3 robust SE; descriptive, n=24)

|                    |   Coef. |   Std.Err. |      z |   P>|z| |   [0.025 |   0.975] |
|:-------------------|--------:|-----------:|-------:|--------:|---------:|---------:|
| Intercept          |  90     |     80.557 |  1.117 |   0.264 |  -67.889 |  247.889 |
| social_media_hours |   7.467 |      9.879 |  0.756 |   0.45  |  -11.896 |   26.829 |
| num_friends        |   5.207 |      6.541 |  0.796 |   0.426 |   -7.613 |   18.027 |
| extraversion       | -53.602 |     53.1   | -1.009 |   0.313 | -157.676 |   50.472 |
| loneliness         | -41.608 |    141.543 | -0.294 |   0.769 | -319.027 |  235.811 |
| is_work            |  12.651 |     21.8   |  0.58  |   0.562 |  -30.077 |   55.38  |
| is_meet            |  20.919 |     30.394 |  0.688 |   0.491 |  -38.651 |   80.49  |

R² = 0.217, n = 24

## OLS: talk_acts ~ attributes (LLM, baseline condition, HC3 robust SE; descriptive, n=24)

|                    |   Coef. |   Std.Err. |      z |   P>|z| |   [0.025 |   0.975] |
|:-------------------|--------:|-----------:|-------:|--------:|---------:|---------:|
| Intercept          |   5.869 |      5.858 |  1.002 |   0.316 |   -5.612 |   17.35  |
| social_media_hours |  -0.289 |      0.609 | -0.474 |   0.635 |   -1.483 |    0.905 |
| num_friends        |   0.019 |      0.464 |  0.041 |   0.967 |   -0.89  |    0.929 |
| extraversion       |   2.842 |      4.141 |  0.686 |   0.493 |   -5.275 |   10.959 |
| loneliness         |  -6.176 |      9.168 | -0.674 |   0.501 |  -24.144 |   11.793 |
| is_work            |   1.183 |      1.602 |  0.738 |   0.461 |   -1.958 |    4.323 |
| is_meet            |   2.427 |      2.297 |  1.057 |   0.291 |   -2.075 |    6.93  |

R² = 0.401, n = 24

## OLS: belonging ~ attributes (LLM, baseline condition, HC3 robust SE; descriptive, n=24)

|                    |   Coef. |   Std.Err. |      z |   P>|z| |   [0.025 |   0.975] |
|:-------------------|--------:|-----------:|-------:|--------:|---------:|---------:|
| Intercept          |   3.162 |      0.684 |  4.622 |   0     |    1.821 |    4.502 |
| social_media_hours |  -0.128 |      0.111 | -1.159 |   0.247 |   -0.345 |    0.089 |
| num_friends        |  -0.025 |      0.052 | -0.475 |   0.635 |   -0.127 |    0.078 |
| extraversion       |   2.251 |      0.82  |  2.746 |   0.006 |    0.645 |    3.858 |
| loneliness         |   0.458 |      1.588 |  0.288 |   0.773 |   -2.654 |    3.57  |
| is_work            |   0.19  |      0.307 |  0.617 |   0.537 |   -0.413 |    0.792 |
| is_meet            |   0.527 |      0.377 |  1.398 |   0.162 |   -0.212 |    1.266 |

R² = 0.510, n = 24

## Behavioral diversity / coherence (baseline condition)

|                               |    LLM |   Rule |
|:------------------------------|-------:|-------:|
| dwell CV                      |  0.399 |  0.574 |
| % never talked to a patron    |  4.167 | 65.417 |
| % left voluntarily            | 29.167 | 58.333 |
| corr(extraversion, talk_acts) |  0.462 |  0.122 |
| corr(SM hours, phone_share)   |  0.633 |  0.452 |
| corr(talk_acts, belonging)    |  0.646 |  0.912 |


## LLM usage

- calls: 2003
- input_tokens: 392005
- output_tokens: 587131
- err_parse: 19
- failed: 8

