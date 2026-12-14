from dotenv import load_dotenv
from tinyfish import TinyFish

from fetch_retailers import SCHEMA, build_goal
from models import UserQuery

load_dotenv()
client = TinyFish(timeout=180.0)

q = UserQuery("iPhone 15 128GB black", pincode="632014")
response = client.agent.run(
    goal=build_goal(q),
    url="https://reliancedigital.in/product/apple-iphone-15-128gb-black-lmiqm4-7533780",
    output_schema=SCHEMA,
)

print("STATUS:", response.status)
print("STEPS:", response.num_of_steps)
print("RESULT:", response.result)
print("ERROR:", response.error)