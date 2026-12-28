import { percent } from "../format.js";

/** Donors the agent proposes, with their score and the reasons for it. */
export default function ScoreTable({ donors, areaNames }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Donor</th>
            <th>Area</th>
            <th className="num">Score</th>
            <th>Chosen because</th>
            <th>Reasons</th>
          </tr>
        </thead>
        <tbody>
          {donors.map((donor) => (
            <tr key={donor.donor_id}>
              <td>{donor.display_name}</td>
              <td>{areaNames[donor.area_id] || donor.area_id}</td>
              <td className="num">{percent(donor.score)}</td>
              <td>{donor.kind === "explore" ? "New donor, little history" : "High score"}</td>
              <td>{donor.top_reasons.join("; ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
