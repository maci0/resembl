; ---- 10022107 ----
?_4578:
    push ebx
    xor ebx, ebx
    cmp dword [?_5622], ebx
    push esi
    push edi
    jnz ?_4579
    push ?_4999
    call near [imp_LoadLibraryA]
    mov edi, eax
    cmp edi, ebx
    jz ?_4582
    mov esi, dword [imp_GetProcAddress]
    push ?_4998
    push edi
    call esi
    test eax, eax
    mov dword [?_5622], eax
    jz ?_4582
    push ?_4997
    push edi
    call esi
    push ?_4996
    push edi
    mov dword [?_5623], eax
    call esi
    mov dword [?_5624], eax
?_4579: mov eax, dword [?_5623]
    test eax, eax
    jz ?_4580
    call eax
    mov ebx, eax
    test ebx, ebx
    jz ?_4580
    mov eax, dword [?_5624]
    test eax, eax
    jz ?_4580
    push ebx
    call eax
    mov ebx, eax
?_4580: push dword [esp+18H]
    push dword [esp+18H]
    push dword [esp+18H]
    push ebx
    call near [?_5622]
?_4581: pop edi
    pop esi
    pop ebx
    ret
