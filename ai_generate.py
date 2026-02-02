import dotenv
import os
import random
import json
from google import genai
from google.genai import types
import requests
from io import BytesIO
from PIL import Image
import db_actions

import logging
from tenacity import retry, stop_after_attempt, wait_fixed

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("bot.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

db_actions.db_init()
dotenv.load_dotenv()


GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
TEXT_MODEL = "models/gemini-3-pro-preview"  # Most powerful for high-quality blog content
IMAGE_MODEL = "models/gemini-2.5-flash-image"

CATEGORIES = os.getenv("CATEGORIES").split(",")

PROMPT_IDEAS_V1 = """
Generate 2 unique and highly engaging blog post ideas related to {category}

Avoid repeating these topics: {existing_topics}.

Each idea should be:
- Relevant for 2025 and beyond
- Easy to write without requiring real-time news updates
- Useful for  AWS Cloud engineers, Cloud Native engineers, Linux System Administrators , or DevOps professionals
- Search engine optimized (SEO-friendly)
- Response should contain only ascii readable characters, no other special characters are allowed
- Category names are case-sensitive and should be an exact match



Return the response as a JSON object formatted like this:
{{
  "category": "{category}",
  "ideas": [
    "Blog Idea 1",
    "Blog Idea 2",
    "Blog Idea 3",
    ...
  ]
}}
"""

PROMPT_CONTENT_V1 = """
Write a structured, high-quality blog post on the topic: {topic}

## Requirements:
1.  **Structure**: logic flow, clear headings, and a strong conclusion.
2.  **Formatting**: Use Markdown.
3.  **Code Snippets**: Include code snippets inside triple backticks (` ``` `) for syntax highlighting.
4.  **Tone**: Professional, technical (for DevOps/Cloud Engineers), yet engaging.
5.  **Images**: You MUST include 2-3 visual placeholders where an image would add value (e.g., diagrams, UI screenshots, or relatable context).
    *   Format: `[GENERATE_IMAGE: detailed description of the image]`
    *   Example: `[GENERATE_IMAGE: A diagram showing the architecture of a GitOps workflow with ArgoCD]`
    *   Example: `[GENERATE_IMAGE: A diagram showing how all components of a GitOps workflow with ArgoCD are connected]`
6.  Make sure the response only contains ascii readable text, no other characters allowed

## Return Format:
Return your response in the following format:

TITLE: Your Blog Post Title Here
---CONTENT---
Your full blog post content in Markdown format goes here...
(Include your [GENERATE_IMAGE: ...] placeholders naturally within the text)
---END---

IMPORTANT: Do not use JSON. Use the exact delimiter format shown above.
"""

PROMPT_THUMBNAIL_V1 = """
Generate an AI-generated image representing the topic: '{topic}'.
    The image should be visually appealing and relevant to the subject. Don't try to insert text into the image. The image should be 1280x720 pixels in size. Return the image as a base64 encoded string.
"""


@retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
def send_prompt(prompt):
    client = genai.Client(api_key=GEMINI_API_KEY)
    logger.info(f"Sending prompt to {TEXT_MODEL}: {prompt[:50]}...")
    try:
        response = client.models.generate_content(
            model=TEXT_MODEL,
            contents=prompt
        )
        return response.text
    except Exception as e:
        logger.error(f"Error generating content: {e}")
        raise e


def generate_topics():
    for category in CATEGORIES:
        # get all existing topics
        existing_topics = db_actions.get_all_topics()
        # concat all topics into a string separated by commas
        existing_topics = ', '.join([topic[2] for topic in existing_topics])
        ideas = send_prompt(PROMPT_IDEAS_V1.format(category=category, existing_topics=existing_topics))
        print(ideas)
        # ideas is a json object, convert it to a python object
        # SECURITY FIX: Use json.loads instead of eval
        try:
            # Remove markdown code blocks if present
            if ideas.startswith('```'):
                ideas = ideas.split('```')[1]
                if ideas.startswith('json'):
                    ideas = ideas[4:]
            ideas = json.loads(ideas.strip())
        except json.JSONDecodeError as e:
            print(f"Error parsing JSON response: {e}")
            return False

        # Add the ideas to the database
        category = ideas['category']
        for idea in ideas['ideas']:
            db_actions.add_topic(category, idea)
    
    return True


def generate_content(topic_id, category, topic):
    # Generate content for the topic
    content = send_prompt(PROMPT_CONTENT_V1.format(topic=topic))
    print(f"Content generated for topic {topic}: {content}")
    
    # Check if content generation failed
    if content is None:
        print("Failed to generate content - API returned None")
        return None
    
    # Parse the delimiter-based format instead of JSON
    try:
        # Extract title
        if "TITLE:" in content:
            title_start = content.index("TITLE:") + 6
            title_end = content.index("---CONTENT---")
            title = content[title_start:title_end].strip()
        else:
            print("Error: Could not find TITLE: in response")
            return None
        
        # Extract content
        if "---CONTENT---" in content and "---END---" in content:
            content_start = content.index("---CONTENT---") + 13
            content_end = content.index("---END---")
            blog_content = content[content_start:content_end].strip()
        else:
            print("Error: Could not find content delimiters in response")
            return None
        
        return {
            "Title": title,
            "Content": blog_content
        }
    except Exception as e:
        print(f"Error parsing response: {e}")
        print(f"Raw response: {content[:500]}...")  # Print first 500 chars for debugging
        return None


@retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
def generate_image(prompt):
    client = genai.Client(api_key=GEMINI_API_KEY)
    try:
        # For Gemini 2.x Flash models, use generate_content with image modality
        response = client.models.generate_content(
            model=IMAGE_MODEL,
            contents=prompt,
            config={'response_modalities': ['IMAGE']}
        )
        
        # Get the inline data
        if response.candidates and response.candidates[0].content.parts:
            part = response.candidates[0].content.parts[0]
            if part.inline_data:
                # Return the image data as bytes that can be saved
                return part.inline_data.data
        
        logger.warning("No image was generated")
        return None
            
    except Exception as e:
        logger.error(f"Error generating image: {e}")
        # Re-raise for retry logic to catch it
        raise e

def generate_thumbnail(topic):
    # Wrapper for backward compatibility
    return generate_image(PROMPT_THUMBNAIL_V1.format(topic=topic))

def process_content_images(content):
    """
    Parses content for [GENERATE_IMAGE: ...] placeholders, generates images,
    and returns a dictionary of {placeholder: image_bytes}.
    """
    import re
    
    # Find all placeholders
    # Format: [GENERATE_IMAGE: description]
    placeholders = re.findall(r'\[GENERATE_IMAGE: (.*?)\]', content)
    
    generated_images = {}
    
    for i, description in enumerate(placeholders):
        print(f"Generating in-article image {i+1}/{len(placeholders)}: {description}")
        full_prompt = f"Generate an image for a tech blog post request: {description}. Make it professional, clean, and relevant to DevOps/Cloud contexts."
        
        image_bytes = generate_image(full_prompt)
        
        if image_bytes:
            # Reconstruct the exact placeholder string to key the dictionary
            placeholder_key = f"[GENERATE_IMAGE: {description}]"
            generated_images[placeholder_key] = image_bytes
            print("  - Success")
        else:
            print("  - Failed to generate image")
            
    return generated_images