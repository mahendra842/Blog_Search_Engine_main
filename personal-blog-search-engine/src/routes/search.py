from flask import Blueprint, jsonify, request
from sqlalchemy import or_, and_, desc
from src.models.blog_post import BlogPost, db
import re

search_bp = Blueprint('search', __name__)

@search_bp.route('/search', methods=['GET'])
def search_posts():
    """
    Search for blog posts based on query parameters
    Query parameters:
    - q: search query (required)
    - limit: number of results to return (default: 20, max: 100)
    - offset: number of results to skip (default: 0)
    - min_authenticity: minimum authenticity score (default: 0.0)
    - sort: sort order ('relevance', 'date', 'authenticity') (default: 'relevance')
    """
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({'error': 'Query parameter "q" is required'}), 400
    
    limit = min(int(request.args.get('limit', 20)), 100)
    offset = int(request.args.get('offset', 0))
    min_authenticity = float(request.args.get('min_authenticity', 0.0))
    sort_by = request.args.get('sort', 'relevance')
    
    # Build the search query
    search_terms = query.lower().split()
    
    # Create search conditions
    search_conditions = []
    for term in search_terms:
        term_condition = or_(
            BlogPost.title.ilike(f'%{term}%'),
            BlogPost.content.ilike(f'%{term}%'),
            BlogPost.keywords.ilike(f'%{term}%'),
            BlogPost.summary.ilike(f'%{term}%'),
            BlogPost.author.ilike(f'%{term}%')
        )
        search_conditions.append(term_condition)
    
    # Combine all search conditions with AND
    base_query = BlogPost.query.filter(
        and_(*search_conditions),
        BlogPost.authenticity_score >= min_authenticity,
        BlogPost.is_personal_blog == True
    )
    
    # Apply sorting
    if sort_by == 'date':
        base_query = base_query.order_by(desc(BlogPost.published_date))
    elif sort_by == 'authenticity':
        base_query = base_query.order_by(desc(BlogPost.authenticity_score))
    else:  # relevance (default)
        # For now, sort by authenticity score as a proxy for relevance
        # In a real implementation, you'd calculate relevance scores
        base_query = base_query.order_by(desc(BlogPost.authenticity_score))
    
    # Get total count for pagination
    total_count = base_query.count()
    
    # Apply pagination
    posts = base_query.offset(offset).limit(limit).all()
    
    # Convert to search results format
    results = [post.to_search_result() for post in posts]
    
    return jsonify({
        'query': query,
        'total_results': total_count,
        'results': results,
        'pagination': {
            'limit': limit,
            'offset': offset,
            'has_more': offset + limit < total_count
        }
    })

@search_bp.route('/posts/<int:post_id>', methods=['GET'])
def get_post_details(post_id):
    """Get full details of a specific blog post"""
    post = BlogPost.query.get_or_404(post_id)
    return jsonify(post.to_dict())

@search_bp.route('/posts', methods=['POST'])
def add_post():
    """Add a new blog post to the index (for testing purposes)"""
    data = request.json
    
    # Validate required fields
    required_fields = ['title', 'content', 'url']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Field "{field}" is required'}), 400
    
    # Check if URL already exists
    existing_post = BlogPost.query.filter_by(url=data['url']).first()
    if existing_post:
        return jsonify({'error': 'Post with this URL already exists'}), 409
    
    # Create new post
    post = BlogPost(
        title=data['title'],
        content=data['content'],
        url=data['url'],
        author=data.get('author'),
        blog_domain=data.get('blog_domain'),
        blog_name=data.get('blog_name'),
        keywords=data.get('keywords', ''),
        summary=data.get('summary'),
        authenticity_score=data.get('authenticity_score', 0.5),
        is_personal_blog=data.get('is_personal_blog', True)
    )
    
    db.session.add(post)
    db.session.commit()
    
    return jsonify(post.to_dict()), 201

@search_bp.route('/stats', methods=['GET'])
def get_stats():
    """Get statistics about the indexed content"""
    total_posts = BlogPost.query.count()
    personal_blogs = BlogPost.query.filter_by(is_personal_blog=True).count()
    avg_authenticity = db.session.query(db.func.avg(BlogPost.authenticity_score)).scalar() or 0
    
    # Get top domains
    top_domains = db.session.query(
        BlogPost.blog_domain,
        db.func.count(BlogPost.id).label('count')
    ).group_by(BlogPost.blog_domain).order_by(desc('count')).limit(10).all()
    
    return jsonify({
        'total_posts': total_posts,
        'personal_blogs': personal_blogs,
        'average_authenticity_score': round(avg_authenticity, 2),
        'top_domains': [{'domain': domain, 'count': count} for domain, count in top_domains]
    })

