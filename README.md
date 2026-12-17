# In-play tennis forecasts

[The empirical studies](studies/README.md) test three candidate signals at different forecast times. Earlier service points helped forecast the next hold. After accounting for player strength and score state, the path to the last break added little. The [paired estimates](studies/tables/postbreak_intervals.csv) show the uncertainty.

```sh
cd studies
python -m pip install -r requirements.txt
python -m unittest discover -v
```

The separate [research framework](reproduction_bundle/README.md) checks chronology and identity reconciliation before later regime studies. Its audit is independent of the completed experiments. The results here cover the 43,027-game hold specification. See the [public study](https://github.com/mattgrant10/symbinterview) for a shorter overview.
