# When to Mock

Mock at **system boundaries** only:
- External third-party APIs (Stripe, Twilio, email providers)
- Time and randomness
- Unowned remote services where no local stand-in exists

Do NOT mock:
- Your own classes, functions, or internal modules
- Internal collaborators
- Databases when an in-memory or local test stand-in (SQLite, PGLite, test container) is available

## Designing for Mockability at System Boundaries

1. **Accept dependencies via injection** rather than instantiating clients inside the module:
   ```typescript
   // Testable
   function processPayment(order, paymentClient) {
     return paymentClient.charge(order.total);
   }
   ```
2. **Prefer narrow SDK-style ports over generic fetchers**:
   ```typescript
   // GOOD: Each operation is independently mockable with a fixed return shape
   const api = {
     getUser: (id) => fetch(`/users/${id}`),
     createOrder: (data) => fetch('/orders', { method: 'POST', body: data }),
   };
   ```
