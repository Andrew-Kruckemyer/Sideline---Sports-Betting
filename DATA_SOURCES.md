# Data attribution and licenses

Sideline uses the following published nflverse release datasets under **Creative Commons Attribution 4.0 International (CC BY 4.0)**:

- NFL game schedules/results: **Lee Sharpe / nfldata via nflverse**. Release: https://github.com/nflverse/nflverse-data/releases/tag/schedules
- Weekly team statistics: **nflverse / nflfastR and its credited data providers**. Release: https://github.com/nflverse/nflverse-data/releases/tag/stats_team
- Game-week injury reports: **nflverse and its credited data providers**. Release: https://github.com/nflverse/nflverse-data/releases/tag/injuries

Dataset publisher: https://github.com/nflverse/nflverse-data

License: https://creativecommons.org/licenses/by/4.0/

Publisher's licensing guidance: https://github.com/nflverse#licensing

Stadium coordinates are drawn from [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) (CC0). Outdoor US game forecasts come from the open [National Weather Service API](https://www.weather.gov/documentation/services-web-api). The app archives each retrieved kickoff forecast with its source URL and retrieval time. Forecasts are displayed for context and are not winner-model inputs.

Sideline displays DraftKings pregame moneylines obtained through [The Odds API](https://the-odds-api.com/sports/nfl-odds.html) under the provider's [terms](https://the-odds-api.com/terms-and-conditions.html). Prices are matched to nflverse games by teams and kickoff and saved with their timestamps. The model is trained separately from these prices. DraftKings identifies the source of the market prices.

Sideline normalizes team abbreviations, aggregates prior games into rolling features and Elo ratings, and adds game-week injury statuses and schedule-listed QB changes to the winner model. The injury rows lack publication timestamps, and historical releases can be revised. Schedule-listed QBs are projections.

Raw downloads, source URLs, content hashes, HTTP metadata, and retrieval times are stored in the ignored `backend/data/nflverse/` directory. Model outputs include version identifiers and training-data cutoffs. Raw datasets and generated artifacts are not committed by default.

A legacy ESPN identifier contained in nflverse's published schedule is used solely to match existing database records.

This records the published dataset licenses, not a legal warranty concerning every upstream right or every use of the application.
