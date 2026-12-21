# Viva notes: questions you should be able to answer

1. **Detection vs risk?** Detection = satellite saw a hotspot. Risk = model's ranking of where weather favours fire tomorrow. Different data, different model, different alert type.
2. **What is the label?** At least one non-low-confidence VIIRS hotspot in the same 0.25° cell on the next day.
3. **Why a time-based split?** Random splits leak neighbouring days into training. We train on early years, tune on 2023 to mid-2024, test after.
4. **Why is accuracy not reported as the headline?** Fire-days are a small fraction of all cell-days, so "never fire" scores high accuracy. We report recall, precision, F1 and PR-AUC.
5. **Why two feature sets?** Weather-only shows what weather alone explains. Adding recent-fire counts mostly learns "fires persist", so it is shown as a comparison and not deployed as the risk model.
6. **Persistence baseline?** "A fire today means a fire tomorrow." Any model has to beat it to be worth running.
7. **How are risk bands set?** Quantiles of validation scores (80/95/99 %), so they are relative rankings, not probabilities.
8. **How do you explain one cell's score?** Replace each factor with its training median and measure the score drop; the top three drops are shown. Permutation importance gives the global view.
9. **What can go wrong?** Crop burning counted as fire, cloud/smoke hiding fires, coarse grid, simplified boundary, no fuel data.
10. **Latency?** FIRMS publishes near-real-time data within about three hours of the overpass; our pipeline adds the time between scheduled pulls.
11. **Why Django, not FastAPI/React?** One language and one deployable app, admin panel for free, and templates + Leaflet were enough for the dashboard.
12. **Which numbers are real?** Only those from `train_risk` run on real FIRMS + ERA5 data. Demo data is synthetic and labelled.
