; ---- 100200C1 ----
?_4187:
    push ebx
    push edi
    push 2
    xor ebx, ebx
    call ?_3610
    pop ecx
    push 3
    pop edi
    cmp dword [?_5814], edi
    jle ?_4191
    push esi
?_4188: mov eax, dword [?_5812]
    mov esi, edi
    shl esi, 2
    mov eax, dword [esi+eax]
    test eax, eax
    jz ?_4190
    test byte [eax+0CH], 0FFFFFF83H
    jz ?_4189
    push eax
    call ?_3029
    cmp eax, -1
    pop ecx
    jz ?_4189
    inc ebx
?_4189: cmp edi, 20
    jl ?_4190
    mov eax, dword [?_5812]
    mov eax, dword [esi+eax]
    add eax, 32
    push eax
    call near [imp_DeleteCriticalSection]
    mov eax, dword [?_5812]
    push dword [esi+eax]
    call ?_3158
    mov eax, dword [?_5812]
    pop ecx
    and dword [esi+eax], 00H
?_4190: inc edi
    cmp edi, dword [?_5814]
    jl ?_4188
    pop esi
?_4191: push 2
    call ?_3615
    pop ecx
    mov eax, ebx
    pop edi
    pop ebx
    ret
