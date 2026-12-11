; ---- 10022497 ----
?_4620:
    push ebp
    mov ebp, esp
    sub esp, 16
    mov eax, dword [ebp+0CH]
    push ebx
    mov ebx, dword [ebp+10H]
    xor edx, edx
    cmp eax, edx
    push esi
    mov dword [ebp-4H], 16462
    mov dword [ebx], edx
    mov dword [ebx+4H], edx
    mov dword [ebx+8H], edx
    jbe ?_4622
    push edi
    mov dword [ebp+10H], eax
?_4621: mov esi, ebx
    lea edi, [ebp-10H]
    movsd
    movsd
    push ebx
    movsd
    call ?_4618
    push ebx
    call ?_4618
    lea eax, [ebp-10H]
    push eax
    push ebx
    call ?_4615
    push ebx
    call ?_4618
    mov eax, dword [ebp+8H]
    and dword [ebp-0CH], 00H
    and dword [ebp-8H], 00H
    movsx eax, byte [eax]
    mov dword [ebp-10H], eax
    lea eax, [ebp-10H]
    push eax
    push ebx
    call ?_4615
    add esp, 28
    inc dword [ebp+8H]
    dec dword [ebp+10H]
    jnz ?_4621
    xor edx, edx
    pop edi
?_4622: cmp dword [ebx+8H], edx
    jnz ?_4623
    mov ecx, dword [ebx+4H]
    mov eax, ecx
    shr eax, 16
    mov dword [ebx+8H], eax
    mov eax, dword [ebx]
    mov esi, eax
    shr esi, 16
    shl ecx, 16
    or esi, ecx
    shl eax, 16
    add dword [ebp-4H], 65520
    mov dword [ebx+4H], esi
    mov dword [ebx], eax
    jmp ?_4622
