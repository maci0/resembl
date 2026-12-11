; ---- 1002146D ----
?_4432:
    push ebp
    mov ebp, esp
    push ecx
    cmp dword [?_5589], 0
    push ebx
    push esi
    push edi
    jnz ?_4433
    mov eax, dword [ebp+8H]
    cmp eax, 65
    jl ?_4441
    cmp eax, 90
    jg ?_4441
    add eax, 32
    jmp ?_4441
?_4433: mov ebx, dword [ebp+8H]
    mov edi, 256
    push 1
    cmp ebx, edi
    pop esi
    jge ?_4437
    cmp dword [?_5477], esi
    jle ?_4434
    push esi
    push ebx
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4435
?_4434: mov eax, dword [?_5475]
    mov al, byte [eax+ebx*2]
    and eax, esi
?_4435: test eax, eax
    jnz ?_4437
?_4436: mov eax, ebx
    jmp ?_4441
?_4437: mov edx, dword [?_5475]
    mov eax, ebx
    sar eax, 8
    movzx ecx, al
    test byte [edx+ecx*2+1H], 0FFFFFF80H
    jz ?_4438
    and byte [ebp+0AH], 00H
    push 2
    mov byte [ebp+8H], al
    mov byte [ebp+9H], bl
    pop eax
    jmp ?_4439
?_4438: and byte [ebp+9H], 00H
    mov byte [ebp+8H], bl
    mov eax, esi
?_4439: push esi
    push 0
    lea ecx, [ebp-4H]
    push 3
    push ecx
    push eax
    lea eax, [ebp+8H]
    push eax
    push edi
    push dword [?_5589]
    call ?_4050
    add esp, 32
    test eax, eax
    jz ?_4436
    cmp eax, esi
    jnz ?_4440
    movzx eax, byte [ebp-4H]
    jmp ?_4441
?_4440: movzx eax, byte [ebp-3H]
    movzx ecx, byte [ebp-4H]
    shl eax, 8
    or eax, ecx
?_4441: pop edi
    pop esi
    pop ebx
    leave
    ret
