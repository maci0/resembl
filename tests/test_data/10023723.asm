; ---- 10023723 ----
?_4865:
    cmp dword [edi], 0
    lea eax, [edi+4H]
    jz ?_4867
?_4866: mov edx, dword [eax]
    inc ecx
    add eax, 4
    test edx, edx
    jnz ?_4866
?_4867: push ebx
    push ebp
    lea eax, [ecx*4+4H]
    push esi
    push eax
    call ?_3109
    mov esi, eax
    pop ecx
    test esi, esi
    mov ebp, esi
    jnz ?_4868
    push 9
    call ?_3352
    pop ecx
?_4868: mov eax, dword [edi]
    mov ebx, edi
?_4869: test eax, eax
    jz ?_4870
    push eax
    add ebx, 4
    call ?_4880
    mov dword [esi], eax
    mov eax, dword [ebx]
    pop ecx
    add esi, 4
    jmp ?_4869
