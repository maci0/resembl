; ---- 1002075F ----
?_4266:
    push ebp
    mov ebp, esp
    push ebx
    push esi
    mov esi, ?_5799
    push edi
    push esi
    call near [imp_InterlockedIncrement]
    mov edi, dword [imp_InterlockedDecrement]
    xor ebx, ebx
    cmp dword [?_5798], ebx
    jz ?_4267
    push esi
    call edi
    push 19
    call ?_3610
    pop ecx
    push 1
    pop ebx
?_4267: push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_4270
    pop ecx
    mov dword [ebp+0CH], eax
    test ebx, ebx
    pop ecx
    jz ?_4268
    push 19
    call ?_3615
    pop ecx
    jmp ?_4269
?_4268: push esi
    call edi
?_4269: mov eax, dword [ebp+0CH]
    pop edi
    pop esi
    pop ebx
    pop ebp
    ret
