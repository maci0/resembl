; ---- 100213FE ----
?_4426:
    push ebx
    xor ebx, ebx
    cmp dword [?_5589], ebx
    jnz ?_4427
    mov eax, dword [esp+8H]
    cmp eax, 65
    jl ?_4431
    cmp eax, 90
    jg ?_4431
    add eax, 32
    pop ebx
    ret
?_4427: push esi
    mov esi, ?_5799
    push edi
    push esi
    call near [imp_InterlockedIncrement]
    cmp dword [?_5798], ebx
    mov edi, dword [imp_InterlockedDecrement]
    jz ?_4428
    push esi
    call edi
    push 19
    call ?_3610
    pop ecx
    push 1
    pop ebx
?_4428: push dword [esp+10H]
    call ?_4432
    test ebx, ebx
    pop ecx
    mov dword [esp+10H], eax
    jz ?_4429
    push 19
    call ?_3615
    pop ecx
    jmp ?_4430
?_4429: push esi
    call edi
?_4430: mov eax, dword [esp+10H]
    pop edi
    pop esi
?_4431: pop ebx
    ret
