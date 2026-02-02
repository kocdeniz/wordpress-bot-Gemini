import requests
import db_actions
import ai_generate
import dotenv
import os
import markdown
import sys
import random

dotenv.load_dotenv()

WORDPRESS_DOMAIN = os.getenv("WORDPRESS_DOMAIN")
WORDPRESS_USERNAME = os.getenv("WORDPRESS_USERNAME")
WORDPRESS_APPLICATION_PASSWORD = os.getenv("WORDPRESS_APPLICATION_PASSWORD")
CATEGORIES = os.getenv("CATEGORIES").split(",")



POST_URL = f"https://{WORDPRESS_DOMAIN}/wp-json/wp/v2/posts"
MEDIA_UPLOAD_URL = f"https://{WORDPRESS_DOMAIN}/wp-json/wp/v2/media"

# Configure basic auth
WORDPRESS_AUTH = (WORDPRESS_USERNAME, WORDPRESS_APPLICATION_PASSWORD)

def get_unpublished_topic():
    # Check if there are any unpublished topics
    while 1:
        # topic_data = db_actions.get_unpublished_topic()
        topic_data = db_actions.get_all_unpublished_topics()
        if not topic_data:
            print("No unpublished topics found, generating now...")
            # Generate topics
            # ai_generate.generate_topics()
            generated = ai_generate.generate_topics()
            if generated:
                continue
            else:
                print("Unable to generate topics. Exiting...")
                sys.exit(1)
        else:
            # Get a random topic from the list
            topic_data = random.choice(topic_data)
            return topic_data

def convert_to_html(markdown_content):
    # Using 'extra' which includes fenced_code (standard ``` blocks).
    # Removed 'codehilite' because it requires external CSS on the WordPress site to look good.
    return markdown.markdown(markdown_content, extensions=['extra'])

def create_categories(category):
    data = {
        'name': category,
        'slug': category.lower(),
        'description': f'Category for {category} posts'
    }
    # Check if the category already exists
    response = requests.get(f"https://{WORDPRESS_DOMAIN}/wp-json/wp/v2/categories?name={category.lower()}", auth=WORDPRESS_AUTH)
    if response.status_code == 200 and len(response.json()) > 0:
        print(f"Category {category} already exists.")
        return
    response = requests.post(f"https://{WORDPRESS_DOMAIN}/wp-json/wp/v2/categories", json=data, auth=WORDPRESS_AUTH)
    if response.status_code == 201:
        print(f"Category {category} created successfully.")
    else:
        print(f"Failed to create category {category}. Status code: {response.status_code}")
        print(response.json())
        sys.exit()

def create_post():
    topic_id, category, topic = get_unpublished_topic()
    print("Generating content for topic:", topic)
    # Generate content for the topic
    content = ai_generate.generate_content(topic_id, category, topic)
    if content is None:
        print("Failed to generate content for the topic")
        return
    
    title = content['Title']
    post_content = content['Content']

def upload_image_to_wordpress(image_bytes, filename):
    """
    Uploads an image to WordPress Media Library.
    Returns the media ID and Source URL.
    """
    # Ensure thumbnails directory exists
    if not os.path.exists('thumbnails'):
        os.mkdir('thumbnails')
        
    file_path = f'thumbnails/{filename}'
    
    # Save image to disk
    with open(file_path, 'wb') as file:
        file.write(image_bytes)
        
    print(f"Uploading {filename} to WordPress...")
    
    # Upload to WordPress
    media_data = {
        'file': open(file_path, 'rb')
    }
    
    try:
        response = requests.post(MEDIA_UPLOAD_URL, files=media_data, auth=WORDPRESS_AUTH)
        if response.status_code == 201:
            data = response.json()
            # Clean up local file
            os.remove(file_path)
            return data['id'], data['source_url']
        else:
            print(f"Failed to upload image: {response.text}")
            return None, None
    except Exception as e:
        print(f"Error uploading image: {e}")
        return None, None

def create_post():
    topic_id, category, topic = get_unpublished_topic()
    print("Generating content for topic:", topic)
    # Generate content for the topic
    content = ai_generate.generate_content(topic_id, category, topic)
    if content is None:
        print("Failed to generate content for the topic")
        return
    
    title = content['Title']
    post_content = content['Content']
    
    # --- Process In-Article Images ---
    print("Processing in-article images...")
    in_article_images = ai_generate.process_content_images(post_content)
    
    for placeholder, image_bytes in in_article_images.items():
        # Create a unique filename for the image
        safe_name = placeholder.replace('[GENERATE_IMAGE:', '').replace(']', '').strip()[:20].replace(' ', '_')
        clean_filename = f"img_{topic_id}_{safe_name}.jpg"
        
        # Upload the image
        img_id, img_url = upload_image_to_wordpress(image_bytes, clean_filename)
        
        if img_url:
            # Replace placeholder with Markdown image syntax
            image_markdown = f"![{safe_name}]({img_url})"
            post_content = post_content.replace(placeholder, image_markdown)
            print(f"Replaced placeholder with image: {img_url}")

    # Convert the content to HTML
    post_content = convert_to_html(post_content)

    # --- Process Thumbnail ---
    print("Generating and uploading thumbnail...")
    thumbnail_bytes = ai_generate.generate_thumbnail(topic)
    
    thumbnail_id = None
    if thumbnail_bytes:
        thumbnail_id, _ = upload_image_to_wordpress(thumbnail_bytes, f"{topic_id}.jpg")
        
    if thumbnail_id:
        print(f"Thumbnail uploaded successfully (ID: {thumbnail_id}).")
    else:
        print("Failed to upload thumbnail, proceeding without it.")

    # Create category if it doesn't exist
    create_categories(category)

    # Get the category ID
    category_response = requests.get(f"https://{WORDPRESS_DOMAIN}/wp-json/wp/v2/categories?name={category.lower()}", auth=WORDPRESS_AUTH)
    try:
        category_id = category_response.json()[0]['id']
    except IndexError:
        print(f"Category ID not found for {category}")
        return

    # Create the post
    print("Creating post...")
    post_data = {
        'title': title,
        'content': post_content,
        'status': 'publish',
        'categories': [category_id]
    }
    
    if thumbnail_id:
        post_data['featured_media'] = thumbnail_id
        
    post_response = requests.post(POST_URL, json=post_data, auth=WORDPRESS_AUTH)

    # Check if the post was created successfully
    if post_response.status_code == 201:
        print(f"Post created successfully: {post_response.json()['link']}")
        # Set the topic as published
        db_actions.set_topic_published(topic_id)
    else:
        print(f"Failed to create post: {post_response.text}")

if __name__ == '__main__':
    # Initialize the database
    db_actions.db_init()
    # Create a post
    create_post()