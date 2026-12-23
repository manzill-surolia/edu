import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { aParcel } from "../testing/builders";
import { ParcelCard } from "./ParcelCard";

test("tells the customer that a held parcel is waiting", () => {
  const html = renderToStaticMarkup(<ParcelCard parcel={aParcel({ status: "held" })} />);
  expect(html).toContain("Waiting for you");
});
