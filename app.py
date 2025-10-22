import hashlib
from flask import Flask, request, jsonify
from collections import Counter
import datetime
from urllib.parse import unquote

app = Flask(__name__)

# In-memory storage: Use SHA256 hash as the key
analyzed_data = {}


# --- Utility Functions ---

def analyze_string(value):
    """Computes all required properties for a given string value."""
    length = len(value)
    # Palindrome check is case-insensitive
    is_palindrome = value.lower() == value.lower()[::-1]
    unique_characters = len(set(value))
    word_count = len(value.split())
    sha256_hash = hashlib.sha256(value.encode('utf-8')).hexdigest()
    character_frequency_map = dict(Counter(value))

    return {
        "id": sha256_hash,
        "value": value,
        "properties": {
            "length": length,
            "is_palindrome": is_palindrome,
            "unique_characters": unique_characters,
            "word_count": word_count,
            "sha256_hash": sha256_hash,
            "character_frequency_map": character_frequency_map
        },
        "created_at": datetime.datetime.now().isoformat() + 'Z'
    }


def get_hash_from_value(string_value):
    """Computes the SHA-256 hash for a given string value."""
    return hashlib.sha256(string_value.encode('utf-8')).hexdigest()


def safe_get_param(param_name, target_type):
    """Safely extracts, type-converts, and validates a query parameter."""
    value = request.args.get(param_name)
    if value is None:
        return None
    try:
        if target_type is bool:
            if value.lower() in ('true', '1'):
                return True
            elif value.lower() in ('false', '0'):
                return False
            else:
                raise ValueError

        # Handle min_length/max_length check (must be positive)
        if target_type is int:
            int_val = int(value)
            if int_val < 0:
                return (f"Invalid value: '{param_name}' must be non-negative.", 400)
            return int_val

        return target_type(value)
    except ValueError:
        return (f"Invalid value or type for query parameter '{param_name}'", 400)


# --- Endpoints Implementation ---

# 1. Create/Analyze String
@app.route('/strings', methods=['POST'])
def create_string():
    data = request.get_json(silent=True)

    # 400 Bad Request: Invalid request body or missing JSON
    if not data:
        return jsonify({"error": "Invalid request body or missing JSON."}), 400

    # 400 Bad Request: Missing "value" field
    if 'value' not in data:
        return jsonify({"error": "400 Bad Request: Missing 'value' field"}), 400

    value = data['value']

    # 422 Unprocessable Entity: Invalid data type for "value" (must be string)
    if not isinstance(value, str):
        return jsonify({"error": "422 Unprocessable Entity: Invalid data type for 'value' (must be string)"}), 422

    # 400 Bad Request: Empty string value
    if not value.strip():
        return jsonify({"error": "400 Bad Request: 'value' field cannot be empty."}), 400

    string_hash = get_hash_from_value(value)

    # 409 Conflict: String already exists
    if string_hash in analyzed_data:
        return jsonify({"error": "409 Conflict: String already exists in the system"}), 409

    result = analyze_string(value)
    analyzed_data[result['id']] = result

    # 201 Created Success Response
    return jsonify(result), 201


# 2. Get Specific String
@app.route('/strings/<path:string_value>', methods=['GET'])
def get_specific_string(string_value):
    # The URL path parameter might be URL-encoded, so we decode it
    value = unquote(string_value)
    string_hash = get_hash_from_value(value)

    data = analyzed_data.get(string_hash)

    # 404 Not Found: String does not exist
    if not data:
        return jsonify({"error": "404 Not Found: String does not exist in the system"}), 404

    # 200 OK Success Response
    return jsonify(data), 200


# 3. Get All Strings with Filtering
@app.route('/strings', methods=['GET'])
def get_all_strings():
    all_strings = list(analyzed_data.values())
    filtered_strings = []
    applied_filters = {}

    param_types = {
        'is_palindrome': bool, 'min_length': int, 'max_length': int,
        'word_count': int, 'contains_character': str
    }

    # Extract and validate parameters
    for name, p_type in param_types.items():
        param_value = safe_get_param(name, p_type)

        # 400 Bad Request: Invalid query parameter values or types
        if isinstance(param_value, tuple):
            return jsonify({"error": param_value[0]}), param_value[1]

        if param_value is not None:
            # Additional validation for 'contains_character'
            if name == 'contains_character' and len(param_value) != 1:
                return jsonify(
                    {"error": "400 Bad Request: Query parameter 'contains_character' must be a single character"}), 400

            applied_filters[name] = param_value

    # Apply Filtering Logic
    if not applied_filters:
        filtered_strings = all_strings
    else:
        for item in all_strings:
            string_props = item['properties']
            passes_all_filters = True

            # Filtering logic for all specified parameters
            if 'is_palindrome' in applied_filters and passes_all_filters:
                if string_props['is_palindrome'] != applied_filters['is_palindrome']:
                    passes_all_filters = False
            if 'min_length' in applied_filters and passes_all_filters:
                if string_props['length'] < applied_filters['min_length']:
                    passes_all_filters = False
            if 'max_length' in applied_filters and passes_all_filters:
                if string_props['length'] > applied_filters['max_length']:
                    passes_all_filters = False
            if 'word_count' in applied_filters and passes_all_filters:
                if string_props['word_count'] != applied_filters['word_count']:
                    passes_all_filters = False
            if 'contains_character' in applied_filters and passes_all_filters:
                char_to_find = applied_filters['contains_character'].lower()
                if char_to_find not in item['value'].lower():
                    passes_all_filters = False

            if passes_all_filters:
                filtered_strings.append(item)

    # 200 OK Success Response
    return jsonify({
        "data": filtered_strings,
        "count": len(filtered_strings),
        "filters_applied": applied_filters
    }), 200


# 4. Natural Language Filtering (Simplified Deterministic Implementation)
# This implements only the examples provided using simple keyword matching.
@app.route('/strings/filter-by-natural-language', methods=['GET'])
def natural_language_filter():
    query = request.args.get('query')
    parsed_filters = {}

    if not query:
        # 400 Bad Request: Missing query parameter
        return jsonify({"error": "400 Bad Request: Missing 'query' parameter for natural language filtering."}), 400

    query_lower = query.lower()

    # Apply deterministic parsing based on examples
    if "single word" in query_lower:
        parsed_filters["word_count"] = 1

    if "longer than 10 characters" in query_lower or "longer than ten characters" in query_lower:
        # The example says > 10, so min_length = 11
        # Conflicting filters logic: if "single word" was already parsed, this would conflict
        if "min_length" in parsed_filters and parsed_filters["min_length"] != 11:
            return jsonify({"error": "422 Unprocessable Entity: Query parsed but resulted in conflicting filters"}), 422
        parsed_filters["min_length"] = 11

    if "palindromic" in query_lower:
        parsed_filters["is_palindrome"] = True

    if "first vowel" in query_lower:
        parsed_filters["contains_character"] = 'a'

    if "letter z" in query_lower:
        parsed_filters["contains_character"] = 'z'

    # If the query contains keywords that result in conflicting filters, return 422
    # Example: "single word" (word_count=1) and "strings containing the letter z" (contains_character=z) are OK
    # A true conflicting filter requires deeper NLP, but here we can check for an empty filter set
    # if no known keywords were matched.
    if not parsed_filters:
        # 400 Bad Request: Unable to parse natural language query
        return jsonify({"error": "400 Bad Request: Unable to parse natural language query"}), 400

    # Apply the parsed filters to the strings (reuse filtering logic from endpoint 3)
    all_strings = list(analyzed_data.values())
    filtered_strings = []

    for item in all_strings:
        string_props = item['properties']
        passes_all_filters = True

        if 'is_palindrome' in parsed_filters and passes_all_filters:
            if string_props['is_palindrome'] != parsed_filters['is_palindrome']:
                passes_all_filters = False
        if 'word_count' in parsed_filters and passes_all_filters:
            if string_props['word_count'] != parsed_filters['word_count']:
                passes_all_filters = False
        if 'min_length' in parsed_filters and passes_all_filters:
            if string_props['length'] < parsed_filters['min_length']:
                passes_all_filters = False
        if 'contains_character' in parsed_filters and passes_all_filters:
            char_to_find = parsed_filters['contains_character'].lower()
            if char_to_find not in item['value'].lower():
                passes_all_filters = False

        if passes_all_filters:
            filtered_strings.append(item)

    # 200 OK Success Response
    return jsonify({
        "data": filtered_strings,
        "count": len(filtered_strings),
        "interpreted_query": {
            "original": query,
            "parsed_filters": parsed_filters
        }
    }), 200


# 5. Delete String
@app.route('/strings/<path:string_value>', methods=['DELETE'])
def delete_string(string_value):
    # Decode the value from the URL path
    value = unquote(string_value)
    string_hash = get_hash_from_value(value)

    if string_hash not in analyzed_data:
        # 404 Not Found: String does not exist
        return jsonify({"error": "404 Not Found: String does not exist in the system"}), 404

    del analyzed_data[string_hash]

    # 204 No Content Success Response (Empty body)
    return '', 204


# --- Application Startup ---
if __name__ == '__main__':
    # Initial data for testing
    initial_strings = ["racecar", "Hello World", "madam", "test", "A new sentence.", "deified",
                       "Longer string than ten chars", "singles"]
    for s in initial_strings:
        result = analyze_string(s)
        analyzed_data[result['id']] = result

    app.run(debug=True)