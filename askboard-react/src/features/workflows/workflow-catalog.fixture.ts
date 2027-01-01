/**
 * The step catalogue as the server sends it (`GET /workflows/catalog`, read from the api on 2026-12-26), for the
 * tests: the forms, the validation and the ETL template are checked against the real field lists.
 */
import type { ICatalog } from './workflow-types';

export const CATALOG = {
  steps: [
    {
      type: 'api',
      layer: 'input',
      name: 'API',
      description: 'REST, webhook, GraphQL, bearer auth',
      icon: 'globe-lock',
      fields: [
        {
          key: 'url',
          label: 'Endpoint URL',
          kind: 'text',
          required: true,
          placeholder: 'https://api.company.com/orders',
          default: null,
          options: []
        },
        {
          key: 'method',
          label: 'HTTP Method',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'GET',
          options: [
            {
              value: 'GET',
              label: 'GET'
            },
            {
              value: 'POST',
              label: 'POST'
            }
          ]
        },
        {
          key: 'auth_type',
          label: 'Authentication Type',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'none',
          options: [
            {
              value: 'none',
              label: 'None'
            },
            {
              value: 'bearer',
              label: 'Bearer token'
            },
            {
              value: 'api_key',
              label: 'API key header'
            },
            {
              value: 'basic',
              label: 'Basic auth'
            }
          ]
        },
        {
          key: 'bearer_token',
          label: 'Bearer Token',
          kind: 'secret',
          required: true,
          placeholder: null,
          default: null,
          options: [],
          show_when: {
            auth_type: ['bearer']
          }
        },
        {
          key: 'api_key_header',
          label: 'Header name',
          kind: 'text',
          required: true,
          placeholder: 'X-API-Key',
          default: null,
          options: [],
          show_when: {
            auth_type: ['api_key']
          }
        },
        {
          key: 'api_key',
          label: 'API key',
          kind: 'secret',
          required: true,
          placeholder: null,
          default: null,
          options: [],
          show_when: {
            auth_type: ['api_key']
          }
        },
        {
          key: 'basic_user',
          label: 'User',
          kind: 'text',
          required: true,
          placeholder: null,
          default: null,
          options: [],
          show_when: {
            auth_type: ['basic']
          }
        },
        {
          key: 'basic_password',
          label: 'Password',
          kind: 'secret',
          required: true,
          placeholder: null,
          default: null,
          options: [],
          show_when: {
            auth_type: ['basic']
          }
        },
        {
          key: 'headers',
          label: 'Request Headers (JSON format)',
          kind: 'json',
          required: false,
          placeholder: '{ "Accept": "application/json" }',
          default: null,
          options: []
        },
        {
          key: 'query',
          label: 'Query Parameters (JSON format)',
          kind: 'json',
          required: false,
          placeholder: '{ "limit": 50 }',
          default: null,
          options: []
        },
        {
          key: 'body',
          label: 'Request Body (JSON format)',
          kind: 'json',
          required: false,
          placeholder: '{ "query": "{ orders { id } }" }',
          default: null,
          options: [],
          help: 'For GraphQL, send the query as {"query": "..."}.',
          show_when: {
            method: ['POST']
          }
        },
        {
          key: 'timeout_seconds',
          label: 'Request Timeout (Seconds)',
          kind: 'number',
          required: false,
          placeholder: null,
          default: 30,
          options: [],
          min: 1,
          max: 120
        },
        {
          key: 'records_path',
          label: 'Records Path',
          kind: 'text',
          required: false,
          placeholder: 'data.items',
          default: null,
          options: [],
          help: 'Where the list of records sits in the reply. Leave it empty when the reply is the list.'
        },
        {
          key: 'pagination',
          label: 'Pagination',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'none',
          options: [
            {
              value: 'none',
              label: 'None'
            },
            {
              value: 'next_link',
              label: 'Next link in reply'
            },
            {
              value: 'page',
              label: 'Page number'
            },
            {
              value: 'cursor',
              label: 'Cursor'
            }
          ]
        },
        {
          key: 'next_link_path',
          label: 'Next Link Path',
          kind: 'text',
          required: true,
          placeholder: 'links.next',
          default: null,
          options: [],
          show_when: {
            pagination: ['next_link']
          }
        },
        {
          key: 'page_param',
          label: 'Page Parameter',
          kind: 'text',
          required: false,
          placeholder: null,
          default: 'page',
          options: [],
          show_when: {
            pagination: ['page']
          }
        },
        {
          key: 'cursor_param',
          label: 'Cursor Parameter',
          kind: 'text',
          required: false,
          placeholder: null,
          default: 'cursor',
          options: [],
          show_when: {
            pagination: ['cursor']
          }
        },
        {
          key: 'cursor_path',
          label: 'Next Cursor Path',
          kind: 'text',
          required: true,
          placeholder: 'meta.next_cursor',
          default: null,
          options: [],
          show_when: {
            pagination: ['cursor']
          }
        },
        {
          key: 'max_pages',
          label: 'Max Pages',
          kind: 'number',
          required: false,
          placeholder: null,
          default: 10,
          options: [],
          show_when: {
            pagination: ['next_link', 'page', 'cursor']
          },
          min: 1,
          max: 50
        }
      ],
      has_error_handling: false,
      defaults: {
        url: null,
        method: 'GET',
        auth_type: 'none',
        api_key_header: null,
        basic_user: null,
        headers: null,
        query: null,
        body: null,
        timeout_seconds: 30,
        records_path: null,
        pagination: 'none',
        next_link_path: null,
        page_param: 'page',
        cursor_param: 'cursor',
        cursor_path: null,
        max_pages: 10
      }
    },
    {
      type: 'upload',
      layer: 'input',
      name: 'Upload',
      description: 'CSV, Excel, Parquet, JSON files',
      icon: 'file-up',
      fields: [
        {
          key: 'file_id',
          label: 'File',
          kind: 'file',
          required: true,
          placeholder: 'Drop a CSV, Excel, Parquet or JSON file, or browse',
          default: null,
          options: [],
          help: 'Up to 100 MB.'
        },
        {
          key: 'sheet',
          label: 'Sheet',
          kind: 'text',
          required: false,
          placeholder: 'First sheet',
          default: null,
          options: [],
          help: 'Excel files only.'
        },
        {
          key: 'header_row',
          label: 'Header row',
          kind: 'switch',
          required: false,
          placeholder: null,
          default: true,
          options: []
        },
        {
          key: 'delimiter',
          label: 'Delimiter',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'auto',
          options: [
            {
              value: 'auto',
              label: 'Detect'
            },
            {
              value: ',',
              label: ','
            },
            {
              value: ';',
              label: ';'
            },
            {
              value: '\t',
              label: 'Tab'
            },
            {
              value: '|',
              label: '|'
            }
          ],
          help: 'CSV files only.'
        }
      ],
      has_error_handling: false,
      defaults: {
        file_id: null,
        sheet: null,
        header_row: true,
        delimiter: 'auto'
      }
    },
    {
      type: 'database',
      layer: 'input',
      name: 'Database',
      description: 'Query a connected database',
      icon: 'database',
      fields: [
        {
          key: 'connection_id',
          label: 'Select source',
          kind: 'connection',
          required: true,
          placeholder: 'Select a source',
          default: null,
          options: [],
          inline: true
        },
        {
          key: 'schema',
          label: 'Database Schema',
          kind: 'text',
          required: false,
          placeholder: 'public',
          default: null,
          options: [],
          inline: true
        },
        {
          key: 'table',
          label: 'Table',
          kind: 'text',
          required: false,
          placeholder: 'table',
          default: null,
          options: [],
          inline: true
        },
        {
          key: 'sql',
          label: 'SQL Query',
          kind: 'sql',
          required: false,
          placeholder: "SELECT * FROM orders WHERE status = 'completed'",
          default: null,
          options: [],
          help: 'One SELECT. When empty, the schema and table are read whole.',
          language: 'sql'
        },
        {
          key: 'known_columns',
          label: 'Known Columns',
          kind: 'column_list',
          required: false,
          placeholder: 'order_id, customer_id, amount',
          default: null,
          options: []
        },
        {
          key: 'read_mode',
          label: 'Read Mode',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'incremental',
          options: [
            {
              value: 'full',
              label: 'Full'
            },
            {
              value: 'incremental',
              label: 'Incremental'
            }
          ]
        },
        {
          key: 'watermark_column',
          label: 'Watermark Column',
          kind: 'text',
          required: true,
          placeholder: 'updated_at',
          default: null,
          options: [],
          help: 'Each run reads only rows above the largest value the last successful run read.',
          show_when: {
            read_mode: ['incremental']
          }
        }
      ],
      has_error_handling: false,
      defaults: {
        connection_id: null,
        schema: null,
        table: null,
        sql: null,
        known_columns: null,
        read_mode: 'incremental',
        watermark_column: null
      }
    },
    {
      type: 'dataset',
      layer: 'input',
      name: 'Dataset',
      description: 'Use an existing governed dataset',
      icon: 'table',
      fields: [
        {
          key: 'dataset_id',
          label: 'Dataset',
          kind: 'dataset',
          required: true,
          placeholder: 'Select a dataset',
          default: null,
          options: []
        },
        {
          key: 'columns',
          label: 'Columns',
          kind: 'columns',
          required: false,
          placeholder: 'All columns',
          default: [],
          options: []
        },
        {
          key: 'row_limit',
          label: 'Row Limit',
          kind: 'number',
          required: false,
          placeholder: 'All rows',
          default: null,
          options: [],
          min: 1
        }
      ],
      has_error_handling: false,
      defaults: {
        dataset_id: null,
        columns: [],
        row_limit: null
      }
    },
    {
      type: 'visual_transform',
      layer: 'processing',
      name: 'Visual Transform',
      description: 'Select, group, filter, aggregate',
      icon: 'wand-sparkles',
      fields: [
        {
          key: 'operation',
          label: 'Operation',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'filter',
          options: [
            {
              value: 'filter',
              label: 'Filter'
            },
            {
              value: 'select',
              label: 'Select columns'
            },
            {
              value: 'group_by',
              label: 'Group by'
            },
            {
              value: 'aggregate',
              label: 'Aggregate'
            },
            {
              value: 'sort',
              label: 'Sort'
            },
            {
              value: 'limit',
              label: 'Limit'
            }
          ]
        },
        {
          key: 'expression',
          label: 'Expression',
          kind: 'text',
          required: true,
          placeholder: 'status = Done',
          default: null,
          options: [],
          help: 'Format for Filter: status = Done',
          hints: {
            filter: 'Format for Filter: status = Done',
            select: 'Format for Select columns: region, revenue',
            group_by: 'Format for Group by: region',
            aggregate: 'Format for Aggregate: sum(revenue) as total',
            sort: 'Format for Sort: revenue desc',
            limit: 'Format for Limit: 100'
          },
          hint_from: 'operation',
          placeholders: {
            filter: 'status = Done',
            select: 'region, revenue',
            group_by: 'region',
            aggregate: 'sum(revenue) as total',
            sort: 'revenue desc',
            limit: '100'
          }
        }
      ],
      has_error_handling: true,
      defaults: {
        operation: 'filter',
        expression: null
      }
    },
    {
      type: 'python',
      layer: 'processing',
      name: 'Python Script',
      description: 'Pandas-style custom function',
      icon: 'code',
      fields: [
        {
          key: 'runtime',
          label: 'Runtime',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'python-3.12',
          options: [
            {
              value: 'python-3.12',
              label: 'Python 3.12'
            }
          ]
        },
        {
          key: 'script',
          label: 'Script',
          kind: 'code',
          required: true,
          placeholder: null,
          default:
            'import pandas as pd\n\ndef transform(input_df: pd.DataFrame) -> pd.DataFrame:\n    df = input_df.copy()\n    # Add your pandas logic here.\n    return df\n',
          options: [],
          language: 'python'
        },
        {
          key: 'timeout_seconds',
          label: 'Timeout (Seconds)',
          kind: 'number',
          required: false,
          placeholder: null,
          default: 60,
          options: [],
          min: 1,
          max: 3600
        }
      ],
      has_error_handling: true,
      defaults: {
        runtime: 'python-3.12',
        script:
          'import pandas as pd\n\ndef transform(input_df: pd.DataFrame) -> pd.DataFrame:\n    df = input_df.copy()\n    # Add your pandas logic here.\n    return df\n',
        timeout_seconds: 60
      }
    },
    {
      type: 'filter',
      layer: 'processing',
      name: 'Filter',
      description: 'Conditions, date windows, null rules',
      icon: 'filter',
      fields: [
        {
          key: 'match',
          label: 'Match',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'all',
          options: [
            {
              value: 'all',
              label: 'All conditions'
            },
            {
              value: 'any',
              label: 'Any condition'
            }
          ],
          inline: true
        },
        {
          key: 'conditions',
          label: 'Conditions',
          kind: 'conditions',
          required: true,
          placeholder: null,
          default: [
            {
              field: null,
              op: '=',
              value: ''
            }
          ],
          options: [
            {
              value: '=',
              label: '='
            },
            {
              value: '!=',
              label: '!='
            },
            {
              value: '>',
              label: '>'
            },
            {
              value: '>=',
              label: '>='
            },
            {
              value: '<',
              label: '<'
            },
            {
              value: '<=',
              label: '<='
            },
            {
              value: 'contains',
              label: 'contains'
            },
            {
              value: 'starts_with',
              label: 'starts with'
            },
            {
              value: 'is_empty',
              label: 'is empty'
            },
            {
              value: 'is_not_empty',
              label: 'is not empty'
            },
            {
              value: 'in_last_days',
              label: 'in last N days'
            }
          ],
          inline: true
        }
      ],
      has_error_handling: true,
      defaults: {
        match: 'all',
        conditions: [
          {
            field: null,
            op: '=',
            value: ''
          }
        ]
      },
      note: "Set the field, operator and value on this node's card in the canvas.",
      card_hint: 'Link an input that has columns, then pick what to filter on.'
    },
    {
      type: 'join',
      layer: 'processing',
      name: 'Join',
      description: 'Join, union, lookup, deduplicate',
      icon: 'git-merge',
      fields: [
        {
          key: 'join_type',
          label: 'Join type',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'inner',
          options: [
            {
              value: 'inner',
              label: 'Inner join'
            },
            {
              value: 'left',
              label: 'Left join'
            },
            {
              value: 'right',
              label: 'Right join'
            },
            {
              value: 'full',
              label: 'Full join'
            },
            {
              value: 'union',
              label: 'Union'
            },
            {
              value: 'lookup',
              label: 'Lookup'
            }
          ],
          inline: true
        },
        {
          key: 'left_key',
          label: 'Left key',
          kind: 'column',
          required: true,
          placeholder: 'Left key',
          default: null,
          options: [],
          show_when: {
            join_type: ['inner', 'left', 'right', 'full', 'lookup']
          },
          inline: true
        },
        {
          key: 'right_key',
          label: 'Right key',
          kind: 'column',
          required: true,
          placeholder: 'Right key',
          default: null,
          options: [],
          show_when: {
            join_type: ['inner', 'left', 'right', 'full', 'lookup']
          },
          inline: true
        }
      ],
      has_error_handling: true,
      defaults: {
        join_type: 'inner',
        left_key: null,
        right_key: null
      },
      note: "Set the join type and keys on this node's card in the canvas.",
      card_hint: 'Link two inputs that have columns to choose the join keys.'
    },
    {
      type: 'aggregate',
      layer: 'processing',
      name: 'Aggregate',
      description: 'Group rows and total them (sum, avg, count)',
      icon: 'calculator',
      fields: [
        {
          key: 'group_by',
          label: 'Group By',
          kind: 'columns',
          required: false,
          placeholder: 'No grouping',
          default: [],
          options: []
        },
        {
          key: 'metrics',
          label: 'Metrics',
          kind: 'metrics',
          required: true,
          placeholder: null,
          default: [
            {
              fn: 'count',
              column: null,
              as: 'count'
            }
          ],
          options: [
            {
              value: 'sum',
              label: 'sum'
            },
            {
              value: 'avg',
              label: 'avg'
            },
            {
              value: 'min',
              label: 'min'
            },
            {
              value: 'max',
              label: 'max'
            },
            {
              value: 'count',
              label: 'count'
            },
            {
              value: 'count_distinct',
              label: 'count distinct'
            }
          ]
        }
      ],
      has_error_handling: true,
      defaults: {
        group_by: [],
        metrics: [
          {
            fn: 'count',
            column: null,
            as: 'count'
          }
        ]
      }
    },
    {
      type: 'deduplicate',
      layer: 'processing',
      name: 'Deduplicate',
      description: 'Remove duplicate records by key columns',
      icon: 'copy',
      fields: [
        {
          key: 'keys',
          label: 'Key Columns',
          kind: 'columns',
          required: false,
          placeholder: 'All columns',
          default: [],
          options: []
        },
        {
          key: 'keep',
          label: 'Keep',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'first',
          options: [
            {
              value: 'first',
              label: 'First'
            },
            {
              value: 'last',
              label: 'Last'
            }
          ]
        },
        {
          key: 'order_by',
          label: 'Order By',
          kind: 'column',
          required: false,
          placeholder: 'Row order',
          default: null,
          options: [],
          help: 'Which row counts as first. Without it, the order the rows arrived in.'
        }
      ],
      has_error_handling: true,
      defaults: {
        keys: [],
        keep: 'first',
        order_by: null
      }
    },
    {
      type: 'field_mapper',
      layer: 'processing',
      name: 'Field Mapper',
      description: 'Pick, reorder and rename columns',
      icon: 'columns',
      fields: [
        {
          key: 'fields',
          label: 'Fields',
          kind: 'field_map',
          required: false,
          placeholder: null,
          default: [],
          options: [],
          help: 'Keep, reorder and rename the columns that arrive.'
        }
      ],
      has_error_handling: true,
      defaults: {
        fields: []
      }
    },
    {
      type: 'clean_na',
      layer: 'processing',
      name: 'Clean NA',
      description: 'Fill in or drop missing (null) values',
      icon: 'sparkles',
      fields: [
        {
          key: 'columns',
          label: 'Columns',
          kind: 'columns',
          required: false,
          placeholder: 'All columns',
          default: [],
          options: []
        },
        {
          key: 'action',
          label: 'Action',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'drop',
          options: [
            {
              value: 'drop',
              label: 'Drop rows with missing values'
            },
            {
              value: 'fill_value',
              label: 'Fill with value'
            },
            {
              value: 'fill_mean',
              label: 'Fill with column mean'
            },
            {
              value: 'fill_median',
              label: 'Fill with column median'
            },
            {
              value: 'fill_previous',
              label: 'Fill with previous value'
            }
          ]
        },
        {
          key: 'fill_value',
          label: 'Fill Value',
          kind: 'text',
          required: true,
          placeholder: '0',
          default: null,
          options: [],
          show_when: {
            action: ['fill_value']
          }
        }
      ],
      has_error_handling: true,
      defaults: {
        columns: [],
        action: 'drop',
        fill_value: null
      }
    },
    {
      type: 'sort',
      layer: 'processing',
      name: 'Sort Rows',
      description: 'Sort records ascending or descending',
      icon: 'arrow-up-down',
      fields: [
        {
          key: 'keys',
          label: 'Sort Keys',
          kind: 'sort_keys',
          required: true,
          placeholder: null,
          default: [
            {
              column: null,
              direction: 'asc'
            }
          ],
          options: [
            {
              value: 'asc',
              label: 'Ascending'
            },
            {
              value: 'desc',
              label: 'Descending'
            }
          ]
        },
        {
          key: 'nulls',
          label: 'Missing values',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'last',
          options: [
            {
              value: 'last',
              label: 'Last'
            },
            {
              value: 'first',
              label: 'First'
            }
          ]
        }
      ],
      has_error_handling: true,
      defaults: {
        keys: [
          {
            column: null,
            direction: 'asc'
          }
        ],
        nulls: 'last'
      }
    },
    {
      type: 'email',
      layer: 'output',
      name: 'Email',
      description: 'Send report, attachment, or alert',
      icon: 'mail',
      fields: [
        {
          key: 'recipients',
          label: 'Recipients',
          kind: 'text',
          required: true,
          placeholder: 'ops@company.com',
          default: null,
          options: [],
          help: 'Comma-separated, up to 50.'
        },
        {
          key: 'trigger',
          label: 'Trigger',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'success',
          options: [
            {
              value: 'success',
              label: 'On success'
            },
            {
              value: 'failure',
              label: 'On failure'
            },
            {
              value: 'always',
              label: 'Always'
            }
          ]
        },
        {
          key: 'subject',
          label: 'Subject',
          kind: 'text',
          required: false,
          placeholder: null,
          default: '{{workflow_name}}: {{status}}',
          options: []
        },
        {
          key: 'template',
          label: 'Message Template',
          kind: 'textarea',
          required: false,
          placeholder: 'Automation completed: {{row_count}} rows',
          default: null,
          options: []
        },
        {
          key: 'attachment',
          label: 'Attachment',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'none',
          options: [
            {
              value: 'none',
              label: 'None'
            },
            {
              value: 'csv',
              label: 'CSV of the result'
            },
            {
              value: 'xlsx',
              label: 'Excel of the result'
            }
          ]
        }
      ],
      has_error_handling: true,
      defaults: {
        recipients: null,
        trigger: 'success',
        subject: '{{workflow_name}}: {{status}}',
        template: null,
        attachment: 'none'
      }
    },
    {
      type: 'slack',
      layer: 'output',
      name: 'Slack',
      description: 'Post to channel with run context',
      icon: 'slack',
      fields: [
        {
          key: 'channel',
          label: 'Channel',
          kind: 'text',
          required: false,
          placeholder: '#data-ops',
          default: null,
          options: [],
          help: 'Needs the Slack bot token. With only a webhook, posts go to the channel the webhook was made for.'
        },
        {
          key: 'trigger',
          label: 'Trigger',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'success',
          options: [
            {
              value: 'success',
              label: 'On success'
            },
            {
              value: 'failure',
              label: 'On failure'
            },
            {
              value: 'always',
              label: 'Always'
            }
          ]
        },
        {
          key: 'template',
          label: 'Message Template',
          kind: 'textarea',
          required: false,
          placeholder: null,
          default: '{{workflow_name}} {{status}}: {{row_count}} rows in {{duration}}',
          options: []
        },
        {
          key: 'include_link',
          label: 'Include run link',
          kind: 'switch',
          required: false,
          placeholder: null,
          default: true,
          options: []
        }
      ],
      has_error_handling: true,
      defaults: {
        channel: null,
        trigger: 'success',
        template: '{{workflow_name}} {{status}}: {{row_count}} rows in {{duration}}',
        include_link: true
      }
    },
    {
      type: 'whatsapp',
      layer: 'output',
      name: 'WhatsApp',
      description: 'Send approved message template',
      icon: 'message-circle',
      fields: [
        {
          key: 'phones',
          label: 'Phone Numbers',
          kind: 'text',
          required: true,
          placeholder: '+14155550123, +919876543210',
          default: null,
          options: [],
          help: 'Numbers in international format, comma-separated, up to 20.'
        },
        {
          key: 'trigger',
          label: 'Trigger',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'success',
          options: [
            {
              value: 'success',
              label: 'On success'
            },
            {
              value: 'failure',
              label: 'On failure'
            },
            {
              value: 'always',
              label: 'Always'
            }
          ]
        },
        {
          key: 'template',
          label: 'Message',
          kind: 'textarea',
          required: false,
          placeholder: null,
          default: '{{workflow_name}}: {{status}}, {{row_count}} rows',
          options: []
        }
      ],
      has_error_handling: true,
      defaults: {
        phones: null,
        trigger: 'success',
        template: '{{workflow_name}}: {{status}}, {{row_count}} rows'
      },
      panel_note:
        'Uses the template set in Settings > Integrations. Without one, only people who messaged your number in the last 24 hours receive it.'
    },
    {
      type: 'store_database',
      layer: 'output',
      name: 'Store to Database',
      description: 'Append, replace or upsert into a table',
      icon: 'cloud-upload',
      fields: [
        {
          key: 'target',
          label: 'Target',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'connection',
          options: [
            {
              value: 'connection',
              label: 'Source'
            },
            {
              value: 'dataset',
              label: 'Workspace dataset (Parquet)'
            }
          ]
        },
        {
          key: 'connection_id',
          label: 'Target source',
          kind: 'connection',
          required: true,
          placeholder: 'Select a source',
          default: null,
          options: [],
          help: 'You need owner access to the source; whoever created it has that by default.',
          show_when: {
            target: ['connection']
          }
        },
        {
          key: 'schema',
          label: 'Schema',
          kind: 'text',
          required: false,
          placeholder: 'public',
          default: null,
          options: [],
          show_when: {
            target: ['connection']
          }
        },
        {
          key: 'dataset_id',
          label: 'Dataset',
          kind: 'dataset',
          required: false,
          placeholder: 'A new dataset named after Target Table',
          default: null,
          options: [],
          show_when: {
            target: ['dataset']
          }
        },
        {
          key: 'table',
          label: 'Target Table',
          kind: 'text',
          required: true,
          placeholder: 'analytics.sales_ready',
          default: null,
          options: []
        },
        {
          key: 'write_mode',
          label: 'Write Mode',
          kind: 'select',
          required: false,
          placeholder: null,
          default: 'append',
          options: [
            {
              value: 'append',
              label: 'Append'
            },
            {
              value: 'replace',
              label: 'Replace'
            },
            {
              value: 'upsert',
              label: 'Upsert'
            },
            {
              value: 'create',
              label: 'Create if missing'
            }
          ]
        },
        {
          key: 'primary_key',
          label: 'Primary Key',
          kind: 'text',
          required: true,
          placeholder: 'id',
          default: null,
          options: [],
          show_when: {
            write_mode: ['upsert']
          }
        }
      ],
      has_error_handling: true,
      defaults: {
        target: 'connection',
        connection_id: null,
        schema: null,
        dataset_id: null,
        table: null,
        write_mode: 'append',
        primary_key: null
      }
    }
  ],
  meta: {
    layers: [
      {
        key: 'input',
        label: 'INPUT',
        band: 'INPUT LAYER',
        settings_title: 'Input node settings',
        section_title: 'Input Configuration'
      },
      {
        key: 'processing',
        label: 'PROCESSING',
        band: 'PROCESSING LAYER',
        settings_title: 'Processing node settings',
        section_title: 'Processing Configuration'
      },
      {
        key: 'output',
        label: 'OUTPUT',
        band: 'OUTPUT LAYER',
        settings_title: 'Output node settings',
        section_title: 'Output Configuration'
      }
    ],
    node_fields: [
      {
        key: 'name',
        label: 'Node Name',
        kind: 'text',
        required: true,
        placeholder: null,
        default: null,
        options: [],
        help: 'Up to 80 characters.'
      },
      {
        key: 'description',
        label: 'Description',
        kind: 'textarea',
        required: false,
        placeholder: null,
        default: null,
        options: [],
        help: 'Up to 300 characters.'
      }
    ],
    error_handling: {
      key: 'error_handling',
      label: 'Error Handling',
      kind: 'select',
      required: false,
      placeholder: null,
      default: 'fail',
      options: [
        {
          value: 'fail',
          label: 'Fail automation'
        },
        {
          value: 'skip',
          label: 'Skip this step and continue'
        },
        {
          value: 'empty',
          label: 'Continue with empty output'
        }
      ]
    },
    template_variables: [
      '{{workflow_name}}',
      '{{status}}',
      '{{row_count}}',
      '{{duration}}',
      '{{run_url}}',
      '{{started_at}}',
      '{{error}}'
    ]
  }
} as unknown as ICatalog;
