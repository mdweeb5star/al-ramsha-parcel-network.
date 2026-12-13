import { describe, expect, it } from "vitest";
import { parseMerchantParcelCsv } from "./bulkCsv";

describe("parseMerchantParcelCsv", () => {
  it("parses required and optional fields including quoted commas and CRLF", () => {
    const rows = parseMerchantParcelCsv(
      "sender_id,recipient_id,origin_station_id,destination_station_id,special_handling_notes,home_delivery_payer\r\ns,r,o,d,\"Keep dry, please\",recipient\r\n",
    );
    expect(rows).toEqual([{
      sender_id: "s", recipient_id: "r", origin_station_id: "o", destination_station_id: "d",
      special_handling_notes: "Keep dry, please", home_delivery_payer: "recipient",
    }]);
  });

  it("rejects malformed columns, invalid payer values, empty and oversized input", () => {
    const header = "sender_id,recipient_id,origin_station_id,destination_station_id";
    expect(() => parseMerchantParcelCsv("" )).toThrow("csv_header_required");
    expect(() => parseMerchantParcelCsv(`${header},unknown\ns,r,o,d,x`)).toThrow("unsupported_csv_column");
    expect(() => parseMerchantParcelCsv(`${header},home_delivery_payer\ns,r,o,d,courier`)).toThrow("csv_invalid_home_delivery_payer:2");
    expect(() => parseMerchantParcelCsv(`${header}\ns,r,o`)).toThrow("csv_column_count:2");
    expect(() => parseMerchantParcelCsv(`${header}\n${Array.from({ length: 101 }, () => "s,r,o,d").join("\n")}`)).toThrow("csv_too_many_rows");
  });
});
