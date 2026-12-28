import { number, percent } from "../format.js";

const FACTORS = {
  donor_supply: ["Eligible donors in the area", (v) => v.toFixed(0)],
  past_turnout_rate: ["Turnout at past campaigns", percent],
  engagement: ["Donors who usually say yes", percent],
  campaign_recency: ["Days since the last campaign", (v) => (v >= 90 ? "90 or more" : v.toFixed(0))],
  availability: ["Not contacted recently", percent],
};

/** The parts of the rule score, for comparison. They add up to the score. */
export default function FactorBreakdown({ factors, score }) {
  return (
    <table>
      <thead>
        <tr>
          <th>Factor</th>
          <th className="num">Value</th>
          <th className="num">Compared with other areas</th>
          <th className="num">Weight</th>
          <th className="num">Points</th>
        </tr>
      </thead>
      <tbody>
        {Object.entries(FACTORS).map(([key, [name, show]]) =>
          factors[key] ? (
            <tr key={key}>
              <td>{name}</td>
              <td className="num">{show(factors[key].value)}</td>
              <td className="num">{percent(factors[key].normalized)}</td>
              <td className="num">{percent(factors[key].weight)}</td>
              <td className="num">{number(factors[key].contribution, 2)}</td>
            </tr>
          ) : null,
        )}
      </tbody>
      <tfoot>
        <tr>
          <td colSpan={4}>Rule score (0 to 1)</td>
          <td className="num">{number(score, 2)}</td>
        </tr>
      </tfoot>
    </table>
  );
}
