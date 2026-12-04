// MOB-03 Today card: the jobs list is capped, so the count never claims the page size is the total.
import { workOrdersLine } from "../src/features/jobs/format";

describe("MOB-03 Today work order count", () => {
  it("uses the server total when present", () => {
    expect(workOrdersLine({ work_orders: new Array(250).fill({}), work_orders_total: 312 })).toBe("312 work orders");
  });
  it("says 250+ at the cap without a total", () => {
    expect(workOrdersLine({ work_orders: new Array(250).fill({}) })).toBe("250+ work orders");
  });
  it("counts small lists exactly", () => {
    expect(workOrdersLine({ work_orders: [{}] })).toBe("1 work order");
    expect(workOrdersLine({ work_orders: [] })).toBe("0 work orders");
  });
});
