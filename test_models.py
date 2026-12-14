from models import UserQuery, validate_query, parse_cards

good = UserQuery("iPhone 15 128GB black", pincode="632014", budget=70000)
print(validate_query(good))      # should print []

vague = UserQuery("iPhone", pincode="123")
print(validate_query(vague))     # should print 4 problems

print(parse_cards("HDFC credit, ICICI debit"))