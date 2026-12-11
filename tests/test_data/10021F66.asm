; ---- 10021F66 ----
?_4559:
    push ebp
    mov ebp, esp
    sub esp, 1300
    lea eax, [ebp-14H]
    push esi
    push eax
    push dword [?_5791]
    call near [imp_GetCPInfo]
    cmp eax, 1
    jne ?_4569
    xor eax, eax
    mov esi, 256
?_4560: mov byte [ebp+eax-114H], al
    inc eax
    cmp eax, esi
    jc ?_4560
    mov al, byte [ebp-0EH]
    mov byte [ebp-114H], 32
    test al, al
    jz ?_4563
    push ebx
    push edi
    lea edx, [ebp-0DH]
?_4561: movzx ecx, byte [edx]
    movzx eax, al
    cmp eax, ecx
    ja ?_4562
    sub ecx, eax
    lea edi, [ebp+eax-114H]
    inc ecx
    mov eax, 538976288
    mov ebx, ecx
    shr ecx, 2
    rep stosd
    mov ecx, ebx
    and ecx, 03H
    rep stosb
?_4562: inc edx
    inc edx
    mov al, byte [edx-1H]
    test al, al
    jnz ?_4561
    pop edi
    pop ebx
?_4563: push 0
    lea eax, [ebp-514H]
    push dword [?_5797]
    push dword [?_5791]
    push eax
    lea eax, [ebp-114H]
    push esi
    push eax
    push 1
    call ?_4515
    push 0
    lea eax, [ebp-214H]
    push dword [?_5791]
    push esi
    push eax
    lea eax, [ebp-114H]
    push esi
    push eax
    push esi
    push dword [?_5797]
    call ?_4050
    push 0
    lea eax, [ebp-314H]
    push dword [?_5791]
    push esi
    push eax
    lea eax, [ebp-114H]
    push esi
    push eax
    push 512
    push dword [?_5797]
    call ?_4050
    add esp, 92
    xor eax, eax
    lea ecx, [ebp-514H]
?_4564: mov dx, word [ecx]
    test dl, 01H
    jz ?_4566
    or byte [?_5796+eax], 10H
    mov dl, byte [ebp+eax-214H]
?_4565: mov byte [?_5794+eax], dl
    jmp ?_4568
?_4566: test dl, 02H
    jz ?_4567
    or byte [?_5796+eax], 20H
    mov dl, byte [ebp+eax-314H]
    jmp ?_4565
?_4567: and byte [?_5794+eax], 00H
?_4568: inc eax
    inc ecx
    inc ecx
    cmp eax, esi
    jc ?_4564
    jmp ?_4575
?_4569: xor eax, eax
    mov esi, 256
?_4570: cmp eax, 65
    jc ?_4572
    cmp eax, 90
    ja ?_4572
    or byte [?_5796+eax], 10H
    mov cl, al
    add cl, 32
?_4571: mov byte [?_5794+eax], cl
    jmp ?_4574
?_4572: cmp eax, 97
    jc ?_4573
    cmp eax, 122
    ja ?_4573
    or byte [?_5796+eax], 20H
    mov cl, al
    sub cl, 32
    jmp ?_4571
?_4573: and byte [?_5794+eax], 00H
?_4574: inc eax
    cmp eax, esi
    jc ?_4570
?_4575: pop esi
    leave
    ret
