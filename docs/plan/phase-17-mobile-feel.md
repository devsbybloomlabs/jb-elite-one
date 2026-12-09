# P17: Mobile feel, clock-in everywhere, My Space, Bloom in Sales

From Angelo's phone review, 2026-12-09. Bar: Apple-quality, gestures work, nothing surprising.

## 17A Shell (phone and desktop)
- Phone top bar is no longer a floating card: a full-width bar attached to the top (safe-area aware, blurred on
  scroll), plain burger icon (no grey circle), a search pill like the desktop "Search" field, avatar on the right.
- Bottom tab bar: no Search and no Menu tabs; smoother show/hide and active-tab animation (spring, GPU transforms).
- Every sheet and drawer can be swiped to dismiss (account sheet, side panels, menus); drag handle works.
- "My day" entry removed; the profile lives at the bottom of the sidebar where Bloom Connect was.
- Bloom Connect and Bloom Engage become buttons inside the Sales module.

## 17B Clock-in everywhere, location in posts, composer shortcuts
- Clock in / out button in the profile side panel and as a card in the feed.
- Clock-in asks for a photo, and if location is off or not allowed, a clear prompt explains how to turn it on and
  allow it for JB Elite One (iOS Safari, Android Chrome, installed app), then retries.
- A post with a location shows the place line and a small map preview that opens the in-app map.
- Composer shortcuts (Task, Event, Expenses, Templates) open as proper phone sheets in place; closing returns to
  the feed without navigating away; the task form is fixed on phones.

## 17C My Space works end to end
- Every My Space page and action works for a regular employee, a field rep and a manager, on phone and desktop.

## 17D Hierarchy and polish
- Rework the areas called out as jumbled for clear visual hierarchy; re-check the whole phone experience.

## Notes
- Camera and GPS only work on secure origins (https or localhost). Testing clock-in on a phone over the LAN address
  needs https.

## Status (documented 2026-12-09)
Built and merged: 17A (attached top bar, five-tab bottom bar, swipe to dismiss for every sheet, Bloom Connect and Engage
buttons in the Deal Room), 17B (clock-in everywhere with permission help, place line and map preview on posts, composer
sheets in place), 17C (My Space pages fixed, then moved into Account > My work by P19). 17D was a polish pass, not a
checklist. The "My day" entry and the My Space sidebar entry are gone; the Me sheet (P19A) replaced them.
Page scroll behind open sheets is frozen by one shared lock (`lib/scrollLock.js`, added after this phase).
