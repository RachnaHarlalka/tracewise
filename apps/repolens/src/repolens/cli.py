from repolens.chat import chat_turn
from repolens.config import SYSTEM_PROMPT_TEXT, TopK
from repolens.embeddings import embed_data
from repolens.ingest import ingest, parse_repo_url, to_zip_url
from repolens.retrieval import search


def main()-> None:
  repo_url = input("Give the GitHub repo URL you want answers about: ")
  try:
    owner, repo, branch = parse_repo_url(repo_url)
    zip_url = to_zip_url(repo_url)
  except ValueError as err:
    print(err)
    return

  chunks,files = ingest(zip_url)
  if not chunks:
    print("Nothing downloaded. Is the repo public?")
    return
  embeddings = embed_data(["search_document: "+chunk.content for chunk in chunks])

  for index, embedding in enumerate(embeddings):
      chunks[index].embedding = embedding

  messages=[
        {
          'role':"system",
          'content':SYSTEM_PROMPT_TEXT
        }
      ]

  while True:
    try:
      user_input = input("User :").strip()
    except (EOFError, KeyboardInterrupt):
      print("\nBye")
      break

    if user_input.lower() == "quit":
      break
    if not user_input:
      continue

    try:
      # The CLI keeps chunks in memory, so it searches here; the API searches Postgres instead.
      results = search(user_input, chunks, TopK)
      response = chat_turn(user_input,messages,results,owner,repo,files)
    except Exception as err:
      print("Error",err)
      continue

    print("AI : ", response.message.content)
    print("Token Input", response.prompt_eval_count)
    print("Token Output", response.eval_count)



if __name__ == "__main__":
  main()






