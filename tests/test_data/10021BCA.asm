; ---- 10021BCA ----
?_4515:
    push ebp
    mov ebp, esp
    push -1
    push ?_4995
    push ?_3881
    mov eax, dword [fs:0H]
    push eax
    mov dword [fs:0H], esp
    sub esp, 24
    push ebx
    push esi
    push edi
    mov dword [ebp-18H], esp
    mov eax, dword [?_5620]
    xor ebx, ebx
    cmp eax, ebx
    jnz ?_4518
    lea eax, [ebp-1CH]
    push eax
    push 1
    pop esi
    push esi
    push ?_4967
    push esi
    call near [imp_GetStringTypeW]
    test eax, eax
    jz ?_4516
    mov eax, esi
    jmp ?_4517
?_4516: lea eax, [ebp-1CH]
    push eax
    push esi
    push ?_4966
    push esi
    push ebx
    call near [imp_GetStringTypeA]
    test eax, eax
    je ?_4525
    push 2
    pop eax
?_4517: mov dword [?_5620], eax
?_4518: cmp eax, 2
    jnz ?_4520
    mov eax, dword [ebp+1CH]
    cmp eax, ebx
    jnz ?_4519
    mov eax, dword [?_5589]
?_4519: push dword [ebp+14H]
    push dword [ebp+10H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    push eax
    call near [imp_GetStringTypeA]
    jmp ?_4526
?_4520: cmp eax, 1
    jne ?_4525
    cmp dword [ebp+18H], ebx
    jnz ?_4521
    mov eax, dword [?_5590]
    mov dword [ebp+18H], eax
?_4521: push ebx
    push ebx
    push dword [ebp+10H]
    push dword [ebp+0CH]
    mov eax, dword [ebp+20H]
    neg eax
    sbb eax, eax
    and eax, 08H
    inc eax
    push eax
    push dword [ebp+18H]
    call near [imp_MultiByteToWideChar]
    mov dword [ebp-20H], eax
    cmp eax, ebx
    jz ?_4525
    mov dword [ebp-4H], ebx
    lea edi, [eax+eax]
    mov eax, edi
    add eax, 3
    and al, 0FFFFFFFCH
    call ?_3168
    mov dword [ebp-18H], esp
    mov esi, esp
    mov dword [ebp-24H], esi
    push edi
    push ebx
    push esi
    call ?_4392
    add esp, 12
    jmp ?_4524
?_4522: push 1
    pop eax
    ret
?_4523: mov esp, dword [ebp-18H]
    xor ebx, ebx
    xor esi, esi
?_4524: or dword [ebp-4H], 0FFFFFFFFH
    cmp esi, ebx
    jz ?_4525
    push dword [ebp-20H]
    push esi
    push dword [ebp+10H]
    push dword [ebp+0CH]
    push 1
    push dword [ebp+18H]
    call near [imp_MultiByteToWideChar]
    cmp eax, ebx
    jz ?_4525
    push dword [ebp+14H]
    push eax
    push esi
    push dword [ebp+8H]
    call near [imp_GetStringTypeW]
    jmp ?_4526
?_4525: xor eax, eax
?_4526: lea esp, [ebp-34H]
    mov ecx, dword [ebp-10H]
    mov dword [fs:0H], ecx
    pop edi
    pop esi
    pop ebx
    leave
    ret
