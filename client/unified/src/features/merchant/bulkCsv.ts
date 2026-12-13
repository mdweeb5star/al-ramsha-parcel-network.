export interface MerchantBulkParcel {
  tracking_number?: string;
  destination_zone_id?: string;
  home_delivery_payer?: "merchant" | "recipient";
  special_handling_notes?: string;
  sender_id: string;
  recipient_id: string;
  origin_station_id: string;
  destination_station_id: string;
}

const requiredColumns = ["sender_id", "recipient_id", "origin_station_id", "destination_station_id"];
const allowedColumns = new Set([
  "tracking_number", "destination_zone_id", "home_delivery_payer", "special_handling_notes",
  ...requiredColumns,
]);

function readCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let value = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (quoted) {
      if (character === '"' && text[index + 1] === '"') { value += '"'; index += 1; }
      else if (character === '"') quoted = false;
      else value += character;
    } else if (character === '"') {
      if (value.length) throw new Error("quote_in_unquoted_field");
      quoted = true;
    } else if (character === ",") {
      row.push(value); value = "";
    } else if (character === "\n" || character === "\r") {
      if (character === "\r" && text[index + 1] === "\n") index += 1;
      row.push(value); value = "";
      if (row.some((cell) => cell.trim())) rows.push(row);
      row = [];
    } else value += character;
  }
  if (quoted) throw new Error("unterminated_quote");
  row.push(value);
  if (row.some((cell) => cell.trim())) rows.push(row);
  return rows;
}

export function parseMerchantParcelCsv(text: string): MerchantBulkParcel[] {
  const [headerRow, ...dataRows] = readCsv(text);
  if (!headerRow) throw new Error("csv_header_required");
  const headers = headerRow.map((cell) => cell.trim().toLowerCase());
  if (new Set(headers).size !== headers.length) throw new Error("duplicate_csv_column");
  if (headers.some((header) => !allowedColumns.has(header))) throw new Error("unsupported_csv_column");
  const missing = requiredColumns.filter((column) => !headers.includes(column));
  if (missing.length) throw new Error(`missing_csv_columns:${missing.join(",")}`);
  if (!dataRows.length) throw new Error("csv_rows_required");
  if (dataRows.length > 100) throw new Error("csv_too_many_rows");
  return dataRows.map((cells, rowIndex) => {
    if (cells.length !== headers.length) throw new Error(`csv_column_count:${rowIndex + 2}`);
    const row = Object.fromEntries(headers.map((header, index) => [header, cells[index].trim()]));
    for (const column of requiredColumns) {
      if (!row[column]) throw new Error(`csv_required_value:${rowIndex + 2}:${column}`);
    }
    if (row.home_delivery_payer && !["merchant", "recipient"].includes(row.home_delivery_payer)) {
      throw new Error(`csv_invalid_home_delivery_payer:${rowIndex + 2}`);
    }
    return {
      sender_id: row.sender_id,
      recipient_id: row.recipient_id,
      origin_station_id: row.origin_station_id,
      destination_station_id: row.destination_station_id,
      ...(row.tracking_number ? { tracking_number: row.tracking_number } : {}),
      ...(row.destination_zone_id ? { destination_zone_id: row.destination_zone_id } : {}),
      ...(row.home_delivery_payer
        ? { home_delivery_payer: row.home_delivery_payer as "merchant" | "recipient" }
        : {}),
      ...(row.special_handling_notes ? { special_handling_notes: row.special_handling_notes } : {}),
    };
  });
}
