import { formatDateTime, number } from "../format.js";

export default function WavesTable({ waves }) {
  if (!waves.length) return <p>No messages have been sent yet.</p>;
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Wave</th>
            <th>Sent</th>
            <th className="num">Donors</th>
            <th className="num">Best scores</th>
            <th className="num">New donors</th>
            <th className="num">Expected to come</th>
          </tr>
        </thead>
        <tbody>
          {waves.map((wave) => (
            <tr key={wave.wave_number}>
              <td>{wave.wave_number}</td>
              <td>{formatDateTime(wave.sent_at)}</td>
              <td className="num">{wave.size}</td>
              <td className="num">{wave.exploit}</td>
              <td className="num">{wave.explore}</td>
              <td className="num">{number(wave.expected)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
