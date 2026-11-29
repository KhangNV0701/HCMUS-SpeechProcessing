| Run | Description | PESQ | ΔPESQ | CSIG | CBAK | COVL | SSNR | STOI | SI-SDR | Params (M) |
|---|---|---|---|---|---|---|---|---|---|---|
| a00_baseline | Full baseline (MP-SENet-style) | 3.172 | 0.000 | 4.45 | 3.74 | 3.87 | 9.86 | 0.949 | 19.12 | 2.05 |
| a01_no_metric_disc | no metric discriminator | 3.050 | -0.123 | 4.38 | 3.64 | 3.77 | 9.25 | 0.948 | 18.58 | 2.05 |
| a02_no_phase_loss | no phase losses | 3.136 | -0.036 | 4.45 | 3.72 | 3.86 | 9.80 | 0.946 | 19.10 | 2.05 |
| a03_mag_only | magnitude-only decoder (noisy phase) | 3.078 | -0.095 | 4.44 | 3.69 | 3.82 | 9.68 | 0.946 | 18.74 | 1.67 |
| a04_lstm_tf_blocks | BiLSTM instead of Conformer | 3.006 | -0.166 | 4.26 | 3.63 | 3.68 | 9.40 | 0.943 | 18.51 | 1.75 |
