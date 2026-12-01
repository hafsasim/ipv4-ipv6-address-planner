# Experimental Evaluation - Org-S on the Mininet + FRRouting lab

Project 16 - IPv4/IPv6 Address Planner (CS3001 Computer Networks, Fall 2026). All values are produced by `sudo python3 simulation/experiments.py` and copied from `output/results/experiments/summary.csv`. Raw data: `per_run.csv` (one row per run) and `raw_pings.csv` (one row per ping target).

## 1. Method

- **Conditions (3) x runs (3) = 9 runs.** Each run pings every host pair and every router interface over IPv4 and IPv6, 20 echo requests per target (0.2 s apart).
- **Impairments** are set with `tc netem` (delay and loss) plus `tc tbf` (10 Mbit/s) on both ends of Link-A and Link-B (R1-eth1, R2-eth1, R1-eth2, R3-eth1). Exact `tc` settings used are saved in `tc_C1.txt`, `tc_C2.txt`, `tc_C3.txt`.
- **Results are grouped by the number of impaired links the path crosses** (0, 1 or 2), because a path through two links gets about double the delay and loss. `all` is the average over every target.
- Values are **mean ± sample standard deviation over the 3 runs**.

| Condition | One-way delay | One-way loss | Expected RTT per impaired link | Expected loss per impaired link | Rate limit |
|---|---|---|---|---|---|
| C1 | 0 ms | 0% | 0 ms | 0% | 10 Mbit/s |
| C2 | 25 ms | 1% | 50 ms | about 2% | 10 Mbit/s |
| C3 | 75 ms | 2.5% | 150 ms | about 5% | 10 Mbit/s |

## 2.1 IPv4 results

| Condition | Impaired links crossed | Runs | Reachability % | Measured loss % | Expected loss % | Measured RTT (ms) | Added RTT (ms) |
|---|---|---|---|---|---|---|---|
| C1 | all targets | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | - | 0.19 ± 0.21 | - |
| C1 | 0 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.09 ± 0.06 | 0 |
| C1 | 1 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.28 ± 0.35 | 0 |
| C1 | 2 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.11 ± 0.04 | 0 |
| C2 | all targets | 3 | 100.00 ± 0.00 | 1.79 ± 0.21 | - | 48.14 ± 0.16 | - |
| C2 | 0 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.06 ± 0.01 | 0 |
| C2 | 1 | 3 | 100.00 ± 0.00 | 1.67 ± 0.90 | 1.99 | 50.53 ± 0.06 | 50 |
| C2 | 2 | 3 | 100.00 ± 0.00 | 4.17 ± 1.44 | 3.94 | 100.95 ± 0.06 | 100 |
| C3 | all targets | 3 | 100.00 ± 0.00 | 4.69 ± 0.91 | - | 140.81 ± 0.64 | - |
| C3 | 0 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.06 ± 0.00 | 0 |
| C3 | 1 | 3 | 100.00 ± 0.00 | 4.29 ± 1.79 | 4.94 | 150.56 ± 0.13 | 150 |
| C3 | 2 | 3 | 100.00 ± 0.00 | 11.11 ± 1.73 | 9.63 | 301.04 ± 0.33 | 300 |

## 2.2 IPv6 results

| Condition | Impaired links crossed | Runs | Reachability % | Measured loss % | Expected loss % | Measured RTT (ms) | Added RTT (ms) |
|---|---|---|---|---|---|---|---|
| C1 | all targets | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | - | 0.08 ± 0.01 | - |
| C1 | 0 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.07 ± 0.01 | 0 |
| C1 | 1 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.08 ± 0.01 | 0 |
| C1 | 2 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.10 ± 0.01 | 0 |
| C2 | all targets | 3 | 100.00 ± 0.00 | 1.79 ± 0.39 | - | 48.28 ± 0.15 | - |
| C2 | 0 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.07 ± 0.01 | 0 |
| C2 | 1 | 3 | 100.00 ± 0.00 | 2.14 ± 0.62 | 1.99 | 50.54 ± 0.05 | 50 |
| C2 | 2 | 3 | 100.00 ± 0.00 | 3.06 ± 1.27 | 3.94 | 100.99 ± 0.14 | 100 |
| C3 | all targets | 3 | 100.00 ± 0.00 | 4.20 ± 0.47 | - | 141.27 ± 0.27 | - |
| C3 | 0 | 3 | 100.00 ± 0.00 | 0.00 ± 0.00 | 0.00 | 0.07 ± 0.01 | 0 |
| C3 | 1 | 3 | 100.00 ± 0.00 | 3.81 ± 0.74 | 4.94 | 150.56 ± 0.02 | 150 |
| C3 | 2 | 3 | 100.00 ± 0.00 | 10.00 ± 0.83 | 9.63 | 301.16 ± 0.26 | 300 |

## 3. Reading the results

- **Reachability stayed at 100% in all 9 runs**, IPv4 and IPv6: the generated configs route correctly even under heavy impairment.
- **RTT matches the configured delay.** One impaired link adds about 50 ms (C2) and 150 ms (C3); two links add about 100 ms and 300 ms. The standard deviation of RTT is under 1 ms in every row.
- **Loss is close to the expected value but noisy.** With only 20 pings per target per run, one lost packet is 5%, so the standard deviation of loss is large (for example C2 IPv4, 2 links: 4.17 ± 1.44 against about 3.94 expected). More pings per run would reduce this.
- **IPv4 and IPv6 behave the same**, as expected: both cross the same links with the same impairments.
- **Paths with 0 impaired links** (a host to its own router) stay near 0 ms and 0% loss in every condition, which confirms that impairments are applied only on the router-to-router links.

## 4. Reproduce

```bash
sudo python3 simulation/experiments.py            # full: 3 runs, 20 pings
sudo python3 simulation/experiments.py --quick    # short trial
```

Chart: `output/results/experiments/rtt_loss_chart.png`

![RTT and loss per condition](output/results/experiments/rtt_loss_chart.png)
