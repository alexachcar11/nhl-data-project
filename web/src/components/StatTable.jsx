import { compareRows, formatInt, formatPct, formatPctPoints, formatSigned } from "../format.js";

export function StatTable({ columns, rows, sort, onSort, rowClassName, renderCell }) {
  const ordered = sort ? rows.slice().sort((a, b) => compareRows(a, b, sort)) : rows;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {columns.map((column) => {
              const aria = !sort || !column.sort
                ? undefined
                : column.sort === sort.key
                  ? (sort.direction === "asc" ? "ascending" : "descending")
                  : "none";
              return (
                <th key={column.key} aria-sort={aria}>
                  {column.sort && onSort ? (
                    <button type="button" className="linkish" data-sort={column.sort} onClick={() => onSort(column.sort)}>
                      {column.label}
                    </button>
                  ) : column.label}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {ordered.map((row) => (
            <tr key={row.key ?? row.player_id ?? row.label} className={rowClassName?.(row) || ""}>
              {columns.map((column) => (
                <td key={column.key} className={column.cellClass?.(row) || ""}>
                  {renderCell ? renderCell(row, column) : formatCell(row, column)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function formatCell(row, column) {
  const value = row[column.key];
  if (column.format === "int") return formatInt(value);
  if (column.format === "pct") return formatPct(value);
  if (column.format === "signed") return formatSigned(value);
  if (column.format === "pctPoints") return formatPctPoints(value);
  if (column.format === "gaxRate") return formatSigned(value == null ? null : value * 100);
  return value ?? "—";
}

export const STAT_COLUMNS = [
  { key: "label", label: "Type" },
  { key: "attempts", label: "Shots", format: "int" },
  { key: "goals", label: "Goals", format: "int" },
  { key: "sh_pct", label: "Shooting %", format: "pct" },
  { key: "mean_xg", label: "xG %", format: "pct" },
  { key: "gax", label: "Goals above xG", format: "signed" },
];
