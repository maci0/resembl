; ---- 10021581 ----
?_4446:
    mov eax, dword [esp+8H]
    push ebx
    push esi
    push edi
    push 32
    mov ebx, dword [esp+14H]
    cdq
    pop ecx
    idiv ecx
    mov esi, eax
    mov eax, dword [esp+14H]
    cdq
    idiv ecx
    lea edi, [ebx+esi*4]
    push edi
    push 31
    pop ecx
    push 1
    pop eax
    sub ecx, edx
    shl eax, cl
    push eax
    push dword [edi]
    call ?_4612
    add esp, 12
    dec esi
    js ?_4448
    lea edi, [ebx+esi*4]
?_4447: test eax, eax
    jz ?_4448
    push edi
    push 1
    push dword [edi]
    call ?_4612
    add esp, 12
    dec esi
    sub edi, 4
    test esi, esi
    jge ?_4447
?_4448: pop edi
    pop esi
    pop ebx
    ret
