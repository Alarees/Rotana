## Module <product_restriction_users>

#### 04.03.2026
#### Version 19.0.1.0.0
#### ADD
- Initial commit for Product Restriction Users

#### 03.12.2026
#### Version 19.0.1.1.0
#### FIX
- New products under an allowed category (and products moved into one) are now visible at once to users restricted by category: the record rule checks the product category on every read instead of copying access onto products when the user is saved.
- Removed the global `is_product` / `is_category` flags and the heavy `res.users.write` loop: saving one user no longer changes what other users can see.
- A user restricted to specific products now sees the products he creates himself.
- The rule applies to `product.template` only (old stock moves and sale lines are not affected).
