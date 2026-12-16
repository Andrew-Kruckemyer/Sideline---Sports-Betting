import { percent } from '../slip'
import type { ModelStatus } from '../types'

export default function ModelPanel({ model }: { model: ModelStatus | undefined }) {
  if (!model?.report) return <div className="performance-section" role="status"><h2>Model report unavailable</h2><p>{model?.message || 'The report appears after the NFL model has loaded.'}</p></div>
  const report = model.report
  const metrics = [
    { name: model.name ?? 'Sideline model', values: report.test },
    { name: 'Elo baseline', values: report.elo_test },
    { name: 'Home win-rate baseline', values: report.home_rate_baseline_test },
  ]
  return <div className="performance-report">
    <section className="performance-section">
      <h2>{report.test_season} test season</h2>
      <div className="performance-metrics">
        <div><span>Winner accuracy</span><strong>{percent(report.test.accuracy)}</strong><small>{report.test.games} decisive games</small></div>
        <div><span>Brier score</span><strong>{report.test.brier.toFixed(3)}</strong><small>Lower is better</small></div>
        <div><span>Log loss</span><strong>{report.test.log_loss.toFixed(3)}</strong><small>Lower is better</small></div>
      </div>
      {model.message && <p className="model-warning">{model.message}</p>}
      <table className="performance-table">
        <thead><tr><th scope="col">Model</th><th scope="col">Accuracy</th><th scope="col">Brier</th><th scope="col">Log loss</th></tr></thead>
        <tbody>{metrics.map(({ name, values }) => <tr key={name}><th scope="row">{name}</th><td>{percent(values.accuracy)}</td><td>{values.brier.toFixed(3)}</td><td>{values.log_loss.toFixed(3)}</td></tr>)}</tbody>
      </table>
    </section>
    {!!report.calibration?.length && <section className="performance-section">
      <h2>Calibration</h2><p>Average predicted home win chance compared with the actual home win rate.</p>
      <table className="performance-table calibration-table">
        <thead><tr><th scope="col">Forecast range</th><th scope="col">Predicted</th><th scope="col">Observed</th><th scope="col">Games</th></tr></thead>
        <tbody>{report.calibration.map(({ range: [low, high], predicted, observed, games }) => <tr key={low}>
          <th scope="row">{Math.round(low * 100)}–{Math.round(high * 100)}%</th>
          <td><div className="calibration-meter"><i style={{ width: percent(predicted) }} aria-hidden="true" /><span>{percent(predicted)}</span></div></td>
          <td><div className="calibration-meter observed"><i style={{ width: percent(observed) }} aria-hidden="true" /><span>{percent(observed)}</span></div></td>
          <td>{games}</td>
        </tr>)}</tbody>
      </table>
    </section>}
    <section className="performance-section">
      <h2>Training and limitations</h2>
      <p>{report.selected} · {model.training_games?.toLocaleString() ?? '—'} training games · Version {model.version}</p>
      <p>Results through {model.results_through ?? '—'}. Advanced team stats through {model.stats_through ?? '—'}.</p>
      <ul>{report.limitations.map(limitation => <li key={limitation}>{limitation}</li>)}</ul>
    </section>
  </div>
}
