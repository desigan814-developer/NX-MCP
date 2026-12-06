# NXOpen and UF/UFUNC Strategy Guide

## Prefer managed NXOpen

Use NXOpen for session and part access, assembly component objects, feature and expression builders, measurements, object attributes, display/highlighting, undo marks, and add-in/tool structure. Keep exact type names and overloads verified against the installed NX version.

## Use UF/UFUNC selectively

Use UFSession and verified UF/UFUNC wrappers for low-level tag queries, geometry evaluation, modeling operations not adequately exposed by NXOpen, or version-specific operations already wrapped by the repository. Isolate each call with:

- the exact function name and target NX release;
- required tag/object types;
- input and output units;
- return-code interpretation;
- ownership/lifetime of returned data;
- conversion between tags and NXOpen objects.

## Verification order

1. Search repository wrappers and existing working examples.
2. Inspect installed NX SDK/help or IntelliSense/object browser.
3. Compile against the target NX references.
4. Run a minimal read-only probe in the live session.
5. Only then use the API in a mutation or large assembly operation.

## Strategy changes after failure

- Replace a guessed overload with a verified overload or wrapper.
- Replace display/name selection with live-object resolution and stable identity.
- Replace prototype geometry with occurrence-aware geometry and transforms.
- Replace a bulk builder operation with smaller transactions and read-back checks.
- Replace an NXOpen gap with a verified UF/UFUNC function, not an unverified guess.
