# WordPress AI Blog Automation Bot

Automate your WordPress blog with AI-generated content and images using Google Gemini.

## What it does

This bot generates blog posts automatically and publishes them to your WordPress site. It uses Google's Gemini AI to:
- Come up with blog post ideas
- Write the actual content
- Generate featured images and in-article images
- Post everything to WordPress

## How it works

1. Checks the database for unpublished topics
2. If there aren't any, generates new topic ideas
3. Picks a topic and generates the blog post content
4. Creates images (featured thumbnail + any in-article images)
5. Publishes to WordPress
6. Marks the topic as published

## Setup

### Install uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Clone and install dependencies

```bash
git clone https://github.com/kocdeniz/wordpress-bot-Gemini.git
cd wordpress-bot-Gemini
uv sync
```

### Configure your .env file

Create a `.env` file:

```env
GEMINI_API_KEY=your_gemini_api_key
WORDPRESS_DOMAIN=yourdomain.com
WORDPRESS_USERNAME=admin
WORDPRESS_APPLICATION_PASSWORD=your_app_password
CATEGORIES=Tech,Programming,DevOps,Cloud
```

### Get your WordPress application password

1. Go to your WordPress admin panel
2. Users → All Users → Click your username
3. Scroll down to "Application Passwords"
4. Create one and copy it to your .env file

### Get your Gemini API key

1. Go to https://aistudio.google.com/apikey
2. Create a new API key
3. Copy it to your .env file

## Usage

Run it once:

```bash
uv run python bot.py
```

Or schedule it with cron to post multiple times a day:

```bash
crontab -e
```

Add this to post 5 times a day (2am, 6am, 10am, 2pm, 6pm):

```
0 02,06,10,14,18 * * * cd /path/to/wordpress-bot-Gemini && /path/to/uv run python bot.py
```

Each run creates one blog post.

## Configuration

Edit categories in your `.env` file:

```env
CATEGORIES=DevOps,AWS,Kubernetes,Docker
```

The bot will randomly pick from these categories when generating topics.

## Adding images to content

The AI automatically adds image placeholders like this:

```
[GENERATE_IMAGE: A diagram showing Kubernetes architecture]
```

These get replaced with actual AI-generated images when publishing.

## Files

- `bot.py` - Main script that handles WordPress publishing
- `ai_generate.py` - Talks to Gemini AI for content/images
- `db_actions.py` - SQLite database stuff for tracking topics
- `run.sh` - Wrapper script for cron jobs (creates logs)

## Database

Uses SQLite to track topics. Each topic has:
- Unique ID
- Category
- Topic text
- Created timestamp
- Published status (true/false)

## Customizing prompts

Edit the prompts in `ai_generate.py`:
- `PROMPT_IDEAS_V1` - How topics are generated
- `PROMPT_CONTENT_V1` - How blog posts are written
- `PROMPT_THUMBNAIL_V1` - How images are created

## AI models used

- `gemini-3-pro-preview` - For writing blog content
- `gemini-2.5-flash-image` - For generating images

## Notes

- Each execution posts exactly one article
- Database prevents duplicate topics
- Logs are saved to `bot.log`
- Failed generations are retried 3 times
- Content is converted from Markdown to HTML automatically

## License

Free to use for whatever you want.
