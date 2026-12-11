; ---- 100215D7 ----
?_4449:
    push ebp
    mov ebp, esp
    push ecx
    push ecx
    mov eax, dword [ebp+0CH]
    push ebx
    push esi
    push edi
    lea edi, [eax-1H]
    push 32
    pop ecx
    and dword [ebp-4H], 00H
    lea ebx, [edi+1H]
    push 32
    mov eax, ebx
    pop esi
    cdq
    idiv ecx
    push 31
    mov ecx, eax
    mov eax, ebx
    cdq
    idiv esi
    mov eax, dword [ebp+8H]
    pop esi
    push 1
    mov dword [ebp-8H], ecx
    lea eax, [eax+ecx*4]
    mov dword [ebp+0CH], eax
    sub esi, edx
    pop edx
    mov ecx, esi
    shl edx, cl
    test dword [eax], edx
    jz ?_4451
    inc ebx
    push ebx
    push dword [ebp+8H]
    call ?_4442
    pop ecx
    test eax, eax
    pop ecx
    jnz ?_4450
    push edi
    push dword [ebp+8H]
    call ?_4446
    pop ecx
    mov dword [ebp-4H], eax
    pop ecx
?_4450: mov eax, dword [ebp+0CH]
?_4451: or edx, 0FFFFFFFFH
    mov ecx, esi
    shl edx, cl
    push 3
    pop ecx
    and dword [eax], edx
    mov eax, dword [ebp-8H]
    inc eax
    cmp eax, ecx
    jge ?_4452
    mov edx, dword [ebp+8H]
    sub ecx, eax
    lea edi, [edx+eax*4]
    xor eax, eax
    rep stosd
?_4452: mov eax, dword [ebp-4H]
    pop edi
    pop esi
    pop ebx
    leave
    ret
