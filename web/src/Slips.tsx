import { FIELD_LABELS, FIELDS, type Pair } from "./api";
import { diff, type Piece } from "./diff";

function Value({ pieces }: { pieces: Piece[] }) {
  if (!pieces.length) return <span className="blank">Blank</span>;
  return pieces.map((p, n) => (p.differs ? <mark key={n}>{p.text}</mark> : <span key={n}>{p.text}</span>));
}

/** Two rows of the spreadsheet: the white original and its pink copy, with the differences marked. */
export function Slips({ pair, joining = false }: { pair: Pair; joining?: boolean }) {
  const fields = FIELDS.filter((f) => pair.first[f] || pair.second[f]);
  return (
    <table className={joining ? "slips joining" : "slips"}>
      <thead>
        <tr>
          <td />
          <th scope="col">Row {pair.first.row}</th>
          <th scope="col">Row {pair.second.row}</th>
        </tr>
      </thead>
      <tbody>
        {fields.map((f) => {
          const a = pair.first[f] ?? "";
          const b = pair.second[f] ?? "";
          // A blank isn't a difference, so only mark characters when both sides have a value.
          const [x, y] = a && b ? diff(a, b) : [a, b].map((text) => (text ? [{ text, differs: false }] : []));
          return (
            <tr key={f}>
              <th scope="row">{FIELD_LABELS[f]}</th>
              <td>
                <Value pieces={x!} />
              </td>
              <td>
                <Value pieces={y!} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export function Reasons({ reasons }: { reasons: string[] }) {
  const against = (r: string) => /different/i.test(r);
  return (
    <ul className="reasons">
      {reasons.map((r) => (
        <li key={r} className={against(r) ? "against" : "for"}>
          {r}
        </li>
      ))}
    </ul>
  );
}
