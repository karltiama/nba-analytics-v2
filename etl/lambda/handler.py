"""
AWS Lambda handler for daily NBA data ETL
Triggered by EventBridge cron at 9:05 AM ET daily
"""
import os
import json
from datetime import date, datetime
from dateutil import tz

# These will be imported from Lambda Layer or deployment package
from backfill_lambda import backfill_yesterday

def lambda_handler(event, context):
    """
    Main Lambda handler function
    
    Args:
        event: EventBridge event (contains schedule info)
        context: Lambda context object
    
    Returns:
        dict: Status and results
    """
    print(f"Lambda triggered at: {datetime.now(tz.UTC)}")
    print(f"Event: {json.dumps(event)}")
    
    try:
        # Run the backfill for yesterday's games
        result = backfill_yesterday()
        
        return {
            'statusCode': 200,
            'body': json.dumps({
                'message': 'ETL completed successfully',
                'result': result
            })
        }
    
    except Exception as e:
        print(f"Error in Lambda handler: {e}")
        import traceback
        traceback.print_exc()
        
        return {
            'statusCode': 500,
            'body': json.dumps({
                'message': 'ETL failed',
                'error': str(e)
            })
        }


