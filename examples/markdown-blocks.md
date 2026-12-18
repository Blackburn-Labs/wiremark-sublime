# Wiremark inside Markdown

Place your cursor in a block for autocomplete and **Open in Wiremark Editor**.
The preview shows both diagrams and maps diagnostics to this file's line numbers.

```wireframe
Wireframe #login w=340 h=290 padding=2
  Stack column spacing=2
    Typography h4 "Sign in"
    TextField "Email"
    TextField "Password"
    Button "Sign in" contained to=#home

Wireframe #home w=340 h=180 padding=2
  Stack column spacing=2
    Typography h4 "Welcome back"
    Button "Sign out" outlined to=#login
```

## Another independent diagram

~~~wireframe
Wireframe w=360 h=200 padding=2
  Stack column spacing=2
    Typography h4 "Ready to publish?"
    Typography "Your changes have been saved."
    Button "Publish" contained
~~~

Normal Markdown and other fenced languages keep their usual highlighting:

```python
print("This is not Wiremark")
```
