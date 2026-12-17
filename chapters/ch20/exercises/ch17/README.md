# Chapter 17 exercise

A sample solution: a monthly model-cost estimate from your own measurements.

- `cost.py` has `monthly_cost`. It takes the tokens each agent uses in one conversation (`Usage`: the model, input tokens, and output tokens, thinking included), the number of conversations a month, and each model's price per million input and output tokens. It returns US dollars a month, to the cent.
- `test_cost.py` uses made-up prices, to check the arithmetic only: with 30,000 conversations, the classifier is $1.32 of a $163.32 bill. The refund agent is the bill.

The file holds no real prices, because they change. Take them from Google's pricing page for the models in `wendlow_support/models.py`. Take the token counts from the `gen_ai.client.token.usage` metric of a deployed bot, or from the `token_usage_v1` figures of an evaluation run (Chapter 15).

The test calls no model and needs no key. Run it from the chapter folder (`~/agents-on-rails/chapters/ch17`):

```bash
python -m pytest -q exercises/ch17
```
