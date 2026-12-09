/**
 * Key actions. Used by <Button info="..."> and by the tour later. [what the button does, what happens next, what to do first].
 */
const DATA = {
  "approve": ["Say yes to this request. It moves to the next approver, or is finished if you are the last one.", "Your name and time are written to the audit trail, and the requester is notified.", "Read the details and any AI check before you approve."],
  "reject": ["Say no to this request and stop it.", "A comment is required. The requester is notified with your reason.", "Say clearly what would need to change."],
  "submit for approval": ["Send this for a decision.", "It goes to the approver set by the authority matrix for its type and amount. You cannot edit it while it waits.", "Check the details and attachments first."],
  "run depreciation": ["Post the month's depreciation for every fixed asset.", "Creates one journal entry per month, cost minus salvage over useful life.", "Run it once a month after the month is reviewed."],
  "mark paid": ["Record that the payroll run has been paid out.", "Moves the run to paid and posts the payroll journal.", "Only click it after the bank transfer is done."],
  "dispatch": ["Ship goods to the customer.", "Creates a shipment, reduces reserved stock and starts tracking.", "Check the carrier and tracking number first."],
  "new customer": ["Add a customer record.", "Gets a customer code, and appears in the pipeline and quotations.", "Search first so you do not create a duplicate."],
  "paste from sheet": ["Add many records by pasting rows from a spreadsheet.", "Rows are checked and you see the result before anything is saved.", "Start with a few rows to check the columns."],
  "clock in": ["Start your work day.", "Records time and, where the attendance rule asks, a photo and your location.", "Clock in when you start, not later."],
  "clock out": ["End your work day.", "Records the time and works out hours worked.", "Clock out before you leave."],
};

export default DATA;
