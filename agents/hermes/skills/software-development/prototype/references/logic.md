# Logic Prototype (Single Shareable HTML State Demo)

Use when the question is about **business logic, state transitions, or data shape**.

## Structure of the Single HTML File

1. **Pure Liftable Logic Module (`<script>`):**
   - A pure reducer `(state, action) => state`, explicit state machine, or pure function set with zero DOM references so it can be lifted directly into production code once validated.
2. **Visible Header & Question:**
   - Title and one-paragraph statement of the exact state/logic question being tested.
3. **Readable Live State Panel:**
   - Displays current state in domain language (`GLOSSARY.md`), highlighting what just changed after each click.
4. **Free-Play Action Buttons:**
   - One button per domain action so the user can poke the state machine in any order.
5. **Guided Walkthrough Tabs:**
   - 3+ scenario tabs (happy path, tricky boundary case, illegal transition attempt). Clicking a walkthrough resets to a known initial state and presents ordered step buttons.
