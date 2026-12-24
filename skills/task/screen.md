# task, a screen

Read this before writing any file under `.browser.screenGlobs`, on every lane.

## Before the first line: what the repo already decided

1. **The sibling screen.** Open the nearest existing screen of the same kind (a list
   next to a list, a form next to a form) and copy its structure: layout, how it
   fetches, how it shows loading and errors, which components it uses.
2. **The house rules and components.** Read first what `kit config get '.browser.uxDocs[]?'`
   names. A `Button`, `EmptyState`, `Dialog` or table the repo
   already has is used, never re-drawn. A new screen that builds its own button is two
   buttons the next change has to keep in step.
3. **The tokens.** Colors, spacing, radius, type and motion come from the repo's
   tokens (`var(--...)`, the theme object, the Tailwind config). A literal that
   matches a token is the token; a literal close to one is a bug.

The spec names all three with their real values. When none exists, it says so, and the
screen uses the platform's defaults rather than inventing a system.

## The states floor

Every interactive element has default, hover, focus, active and disabled; every
screen that loads data has loading, empty and error. Ship none of them half-done.

- **Loading** keeps the layout: a skeleton or the house loader, not a page that jumps.
- **Empty** says which kind it is, because each needs a different answer: first use
  (what will be here and the action that starts it), cleared by the user (how to
  recreate), no results (which filter to clear), no permission (why, and who grants
  it), failed to load (that is the error state).
- **Error** names the problem and the recovery, keeps what the user typed, and
  offers a retry when the failure can be transient.
- **Disabled** says why when the reason is not obvious from the screen.

## Harden what the user can break

- Long text: a 100-character name, an unbroken string. `min-width: 0` on flex
  children that hold text, and a wrap or truncate decision per field.
- Double submit: the action disables or ignores a second click while in flight.
- A destructive action asks, and the confirm button names what it does ("Excluir
  medição"), never OK, Yes, Submit or Confirm alone.
- Every control is reachable and visible by keyboard: a `:focus-visible` style
  whenever the default outline is removed, a label on every input and icon button.
- Motion conveys a state change, 150 to 250 ms, and every transition or animation
  has a `prefers-reduced-motion` path.

## Refuse

Gradient text, a colored border thicker than 1px on one side of a card or alert,
nested cards, a modal where an inline edit works, a font size below 12px, an `<img>`
without `alt`. Each is a default a model reaches for, not a decision.

## Then check it

`kit design` scans the lines this branch added under the screen globs for what a
static read can catch: gradient text, side stripes, bounce easing, tiny text, tight
leading, literals off the tokens, images without alt, outlines removed without a
focus style, motion without a reduced-motion path. A finding is fixed, or silenced
on its line with `design-ignore: <rule> who decided: <evidence>`; adding a token to
make a literal pass is the same finding.

`kit screens --probe` then opens every route that reaches a changed screen, brings the app up
and down by itself, and measures it at each viewport: contrast, cut or tiny text, sideways
scroll (at 320px too), targets under 24px, controls with no name, focus nobody can see, page errors, failed
requests, and what the screen does while its data is pending, failing and empty. What it
measures is a fact, so fix it when this change caused it. What it cannot measure is why you
open the shots with Read, the smallest width first: is the main action where a person looks,
would somebody who never saw it know what to do next. Shoot the sibling too, with `--route`,
and compare: does it look like the same app, do the words match the ones the app already uses.

## Then use it once

Measuring a screen does not say that a save succeeds. When a browser tool is at hand, and
`kit screens --preflight` prints `ready`, bring the app up with `browser.start` and do in one
script what the person will do: the main action, then the same action refused by the server,
then with the keyboard alone, Escape while it is in flight included. What has to change on the
screen is what the spec says, and the request that went out is the proof. The config names the
variables of a test login; never use a real person's. A preflight blocker is a line in the
report, never something to work around.
