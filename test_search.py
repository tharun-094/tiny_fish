from dotenv import load_dotenv
from tinyfish import TinyFish

load_dotenv()          # reads your .env file
client = TinyFish()

response = client.search.query("iPhone 15 128GB black price India")
for result in response.results[:5]:
    print(result.title, result.url)