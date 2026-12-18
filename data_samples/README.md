# data_samples

`summary.json` holds small precomputed aggregates of the historical
datasets (KPIs, state rows, trends, recent events, quality reports), so the
historical views still work on the deployed site where the full `data/`
folder (parquet files) is not present.

Generate or refresh it on the machine that has `data/`:

```powershell
python manage.py export_data_samples
```

Then commit `data_samples/summary.json` to git and redeploy. Live features
(My Storm Plan, NWS winter alerts, 7-day outlook) never depend on this file.
