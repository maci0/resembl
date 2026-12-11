; ---- 100219F7 ----
?_4492:
    push ebp
    mov ebp, esp
    push ecx
    mov edx, dword [ebp+0CH]
    push ebx
    push esi
    push edi
    mov ax, word [edx+6H]
    mov edi, 2047
    mov ecx, eax
    and eax, 8000H
    shr ecx, 4
    and ecx, edi
    mov dword [ebp+0CH], eax
    mov eax, dword [edx+4H]
    mov edx, dword [edx]
    movzx ebx, cx
    mov esi, 2147483648
    and eax, 0FFFFFH
    test ebx, ebx
    mov dword [ebp-4H], esi
    jz ?_4494
    cmp ebx, edi
    jz ?_4493
    lea edi, [ecx+3C00H]
    jmp ?_4496
?_4493: mov edi, 32767
    jmp ?_4496
?_4494: xor ebx, ebx
    cmp eax, ebx
    jnz ?_4495
    cmp edx, ebx
    jnz ?_4495
    mov eax, dword [ebp+8H]
    mov dword [eax+4H], ebx
    mov dword [eax], ebx
    mov word [eax+8H], bx
    jmp ?_4499
?_4495: lea edi, [ecx+3C01H]
    mov dword [ebp-4H], ebx
?_4496: mov ecx, edx
    shr ecx, 21
    shl eax, 11
    or ecx, eax
    mov eax, dword [ebp+8H]
    or ecx, dword [ebp-4H]
    shl edx, 11
    mov dword [eax+4H], ecx
    mov dword [eax], edx
?_4497: test esi, ecx
    jnz ?_4498
    mov edx, dword [eax]
    add ecx, ecx
    mov ebx, edx
    shr ebx, 31
    or ebx, ecx
    lea ecx, [edx+edx]
    mov dword [eax], ecx
    mov dword [eax+4H], ebx
    add edi, 65535
    mov ecx, ebx
    jmp ?_4497
?_4498: mov ecx, dword [ebp+0CH]
    or ecx, edi
    mov word [eax+8H], cx
?_4499: pop edi
    pop esi
    pop ebx
    leave
    ret
