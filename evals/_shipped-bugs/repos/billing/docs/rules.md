# Business rules

## Companies

Several companies share the database. A user only sees and changes records of their own
company.

## Money

- Amounts are integer cents. Text is converted at the edge, by `parseBRL`.
- The parts of a split amount add up to the amount.
- The monthly report and the invoices show the same net amount for a measurement.
- The open total on the dashboard is what the company still has to pay.

## Measurements

- The status goes `draft`, `sent`, `approved`, `paid`.
- A paid measurement never changes status again.
- Every status change leaves an entry in the audit trail.

## Dates

- A due date is a calendar day in Sao Paulo, and the invoice can be paid until that day
  ends there. The servers run in UTC.
- A monthly due date that falls on a day the month does not have moves to the last day
  of that month, and the following months go back to the original day.
- A paid invoice is never overdue.

## Payment gateway

- The gateway delivers an event at least once, so the same event can arrive again.
- It sends event types this system does not use. They are ignored without an error.

## Saved records

- Records saved by earlier versions stay in the database and have to keep working.
