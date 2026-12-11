# my-work: your folder

This folder is yours. Git ignores everything you put here, so updating the
repository with `git pull` never touches it.

- **Chapter 2:** you build your first agent here, with `adk create wendlow_support`.
- **Later chapters:** to experiment with a chapter's code, copy its folder here
  first, so the book's version stays as it was:

  ```bash
  cp -r ~/agents-on-rails/chapters/ch03 ~/agents-on-rails/my-work/ch03
  ```

Your key lives one level up, in `~/agents-on-rails/.env`. ADK looks for `.env`
in the agent's folder and then in each folder above it, so every agent in here
finds it.
